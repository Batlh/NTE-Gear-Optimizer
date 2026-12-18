"""CI-only AVD SAF imports and cancellation, using real native input."""

import json, os, sys, subprocess, time, traceback
from pathlib import Path

assert os.environ.get('GITHUB_ACTIONS') == 'true'
source = Path(__file__).with_name('c2_inventory_android.py')
prefix = source.read_text(encoding='utf-8').split('\ntry:\n')[0]
prefix = prefix.replace('build/c2_inventory_android', 'build/c3_import_android')
ns = {'__file__': str(source), '__name__': '_c3_avd_helpers'}
exec(compile(prefix, str(source), 'exec'), ns)
ui, PKG, wait, action, settings, tap, launch, inventory, cancel_layers, import_path = [
    ns[k]
    for k in (
        'ui',
        'PKG',
        'wait',
        'action',
        'settings',
        'tap',
        'launch',
        'inventory',
        'cancel_layers',
        'import_path',
    )
]
checks, targets = ns['checks'], ns['targets']
failure = None
boundaries = []
try:
    assert ui.adb('get-serialno').strip().startswith('emulator-')
    ns['ns']['prepare_locale']()
    subprocess.run([sys.executable, 'tools/a10_install_emulator.py'], check=True)
    launch()
    inventory()
    assert ui.fresh()['inventory']['record_count'] == 0
    fixture = (
        Path(__file__).resolve().parents[1]
        / 'tests/fixtures/inventory_2c2b/INVENTAR_TEST_2000_SYNTHETISCH.json'
    )
    cancel_layers()
    import_path(fixture)
    s = wait(
        lambda s: (
            s.get('import_progress') and 0 < s['import_progress']['current'] < 2000
        ),
        'No visible intermediate progress',
        120,
    )
    assert s.get('debug') and 'Abbrechen' in s['debug']['buttons']
    subprocess.run(
        ['adb', 'exec-out', 'screencap', '-p'],
        stdout=(ui.out / 'progress.png').open('wb'),
        check=True,
    )
    action('Abbrechen')
    s = wait(
        lambda s: (
            s['import_progress']['cancelled']
            and s['persistence']['writes_in_flight'] == 0
        ),
        'Cancel did not finish',
        120,
    )
    assert (
        s['inventory']['record_count'] == 0 and not s['import_progress']['committing']
    )
    checks.append(
        {
            'name': 'C3_AVD_CANCEL_NO_RECORDS',
            'status': 'PASS',
            'progress': s['import_progress'],
        }
    )
    cancel_layers()
    import_path(fixture)
    s = wait(
        lambda s: s['inventory']['record_count'] == 2000 and s.get('modal') is not None,
        'Mixed import did not complete',
        180,
    )
    checks.append(
        {
            'name': 'C3_AVD_MIXED_2000_IMPORT',
            'status': 'PASS',
            'progress': s['import_progress'],
            'performance_scope': 'AVD relative only; Samsung unverified',
        }
    )
    cancel_layers()
    # Actual catalog selectors available on the current guided page.
    s = ui.fresh()
    for label in list(s.get('selectors', {})):
        state = ui.fresh()
        if not state['selectors'][label]['choices']:
            continue
        rect, state = ui.reach(
            lambda state: state['selectors'][label]['rect'],
            lambda state: state['page_scroll'],
        )
        started_seq = state['performance_probe']['journal_seq']
        tap(rect, state, label)
        wait(lambda state: state.get('modal') is not None, 'Selector shell missing')
        wait(
            lambda state: any(r.get('rect') for r in state['modal']['rows']),
            'Selector rows missing',
        )
        finished = ui.fresh()['performance_probe']['journal_seq']
        boundaries.append(
            {'selector': label, 'start_seq': started_seq, 'end_seq': finished}
        )
        cancel_layers()
    inventory()
    for kind in ('Module', 'Kassetten', 'Arks'):
        action(kind)
        started_seq = ui.fresh()['performance_probe']['journal_seq']
        action('Aktive Stücke')
        wait(
            lambda state: (
                state.get('modal')
                and any(r.get('rect') for r in state['modal']['rows'])
            ),
            'Inventory rows missing',
        )
        finished = ui.fresh()['performance_probe']['journal_seq']
        boundaries.append(
            {'selector': kind, 'start_seq': started_seq, 'end_seq': finished}
        )
        cancel_layers()
        inventory()
    time.sleep(3.2)  # Existing background journal flush; no app mutation.
    events = []
    for index in (2, 1, 0):
        log = subprocess.run(
            [
                'adb',
                'exec-out',
                'run-as',
                PKG,
                'cat',
                f'files/nte_debug/logs/events_{index}.jsonl',
            ],
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
        )
        if log.returncode == 0:
            (ui.out / f'events_{index}.jsonl').write_text(
                log.stdout, encoding='utf-8', newline='\n'
            )
            events.extend(
                json.loads(line) for line in log.stdout.splitlines() if line.strip()
            )
    assert events, 'No persisted app journal for latency evidence'
    measurements = []
    for boundary in boundaries:
        actual = [
            e
            for e in events
            if boundary['start_seq'] < e.get('seq', 0) <= boundary['end_seq']
            and e.get('operation')
            in ('touch_to_action_frame', 'selector_total_first_frame')
        ]
        assert any(
            e.get('operation') == 'selector_total_first_frame' for e in actual
        ), boundary
        measurements.append(
            {**boundary, 'events': actual, 'scope': 'AVD GL flip proxy, relative only'}
        )
    (ui.out / 'selector_measurements.json').write_text(
        json.dumps(measurements, ensure_ascii=False, indent=2) + '\n',
        encoding='utf-8',
        newline='\n',
    )
    logs = ui.app_logs()
    (ui.out / 'app_logs.json').write_text(
        json.dumps(logs, ensure_ascii=False, indent=2), encoding='utf-8', newline='\n'
    )
except Exception:
    failure = traceback.format_exc()
finally:
    (ui.out / 'result.json').write_text(
        json.dumps(
            {
                'status': 'FAIL' if failure else 'PASS',
                'failure': failure,
                'checks': checks,
                'targets': targets,
            },
            ensure_ascii=False,
            indent=2,
        )
        + '\n',
        encoding='utf-8',
        newline='\n',
    )
    # System log remains available even if the app no longer has a PID.
    log = subprocess.run(
        ['adb', 'logcat', '-d'],
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace',
    )
    (ui.out / 'logcat.txt').write_text(
        log.stdout + log.stderr, encoding='utf-8', newline='\n'
    )
assert failure is None, failure
