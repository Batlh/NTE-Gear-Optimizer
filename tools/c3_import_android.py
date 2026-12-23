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


class BoundaryEvidence(list):
    """Preserve each completed native timing before bounded app logs rotate."""

    def __init__(self):
        super().__init__()
        self.events = {}
        self.session = None
        self.snapshots = []

    def merge(self, rows):
        for event in rows:
            if self.session is None:
                self.session = event['session']
            assert event['session'] == self.session, (
                'App restarted during selector test'
            )
            old = self.events.get(event['seq'])
            assert old is None or old == event, 'Conflicting raw journal sequence'
            self.events[event['seq']] = event

    def append(self, boundary):
        from native_journal import read_journal

        # Timing ends BEFORE this diagnostic transfer. No app retention change,
        # synthetic input, omitted assertion, or timing fallback is introduced.
        time.sleep(3.2)
        directory = ui.out / 'journal_snapshots' / f'{len(self) + 1:04d}'
        directory.mkdir(parents=True, exist_ok=False)
        rows = read_journal(PKG, directory)
        self.merge(rows)
        self.snapshots.append(directory.relative_to(ui.out).as_posix())
        super().append(boundary)


boundaries = BoundaryEvidence()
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
    assert s['import_progress']['record_validations'] == 2000, s['import_progress']
    history = s['import_progress']['progress_history']
    assert [h['progress_percent'] for h in history] == sorted(
        h['progress_percent'] for h in history
    ), history
    assert [h['current'] for h in history] == sorted(h['current'] for h in history), (
        history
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
    import re

    def private_inventory_hashes():
        listing = ui.adb('exec-out', 'run-as', PKG, 'find', 'files', '-type', 'f')
        names = sorted(name for name in listing.splitlines() if '/inventory/' in name)
        assert names, 'No private inventory files for no-write evidence'
        result = {}
        for name in names:
            assert re.fullmatch(
                r'files/[A-Za-z0-9_./-]+', name
            ) and '..' not in name.split('/')
            line = ui.adb('exec-out', 'run-as', PKG, 'sha256sum', name).strip()
            digest = line.split()[0]
            assert re.fullmatch(r'[a-f0-9]{64}', digest) and name in line, line
            result[name] = digest
        return result

    before_hashes = private_inventory_hashes()
    import_path(fixture)
    s = wait(
        lambda s: s.get('modal') is not None and s['inventory']['record_count'] == 2000,
        'Unchanged repeated import result missing',
        180,
    )
    unchanged = s['import_progress']
    assert unchanged['record_validations'] == 2000 and not unchanged['committing'], (
        unchanged
    )
    assert unchanged['stage'] == 'Unverändert' and unchanged['progress_percent'] == 100
    after_hashes = private_inventory_hashes()
    assert before_hashes == after_hashes
    checks.append(
        {
            'name': 'C3_AVD_REPEAT_2000_NO_WRITES',
            'status': 'PASS',
            'before_inventory_hashes': before_hashes,
            'after_inventory_hashes': after_hashes,
            'progress': unchanged,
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
    # Read-only descriptors from the exact same staged source/catalog. Actual
    # opening/unknown selection uses native taps, never model/property writes.
    from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
    from nte_gear_optimizer_app.inventory_draft import new_record
    from nte_gear_optimizer_app.inventory_fields import fields

    catalog = load_extended_catalog()
    for kind, record_type in [
        ('Module', 'MODULE'),
        ('Kassetten', 'CARTRIDGE'),
        ('Arks', 'ARK'),
    ]:
        action(kind)
        action('Neues Stück')
        for spec in fields(new_record(record_type, catalog), catalog):
            if spec['kind'] != 'choice':
                continue
            started_seq = ui.fresh()['performance_probe']['journal_seq']
            if spec['path'] == 'native_shape_id':
                action('Form:')
                s = wait(
                    lambda s: (
                        s.get('debug') and 'Form unbekannt' in s['debug']['buttons']
                    ),
                    'Friendly shape gallery missing',
                )
                labels = list(s['debug']['buttons'])
                assert len(labels) == 14 and 'Zurück' in labels, labels
                assert all('SHAPE_' not in label for label in labels), labels
                boundaries.append(
                    {
                        'selector': kind + ' / ' + spec['path'],
                        'component': 'friendly_shape_action_gallery',
                        'required_operation': 'touch_to_action_frame',
                        'start_seq': started_seq,
                        'end_seq': s['performance_probe']['journal_seq'],
                    }
                )
                action('Form unbekannt')
                wait(
                    lambda s: (
                        s.get('debug') is not None
                        and any(
                            label.startswith('Form: unbekannt')
                            for label in s['debug']['buttons']
                        )
                    ),
                    'Unknown shape not restored in real form',
                )
                continue
            action(spec['label'] + ':')
            s = wait(
                lambda s: (
                    s.get('modal')
                    and any(row.get('rect') for row in s['modal']['rows'])
                ),
                'Form selector options missing',
            )
            finished = s['performance_probe']['journal_seq']
            boundaries.append(
                {
                    'selector': kind + ' / ' + spec['path'],
                    'start_seq': started_seq,
                    'end_seq': finished,
                }
            )
            ns['select_id'](None)
            wait(
                lambda s: s.get('debug') is not None,
                'Form not restored after unknown selection',
            )
        action('Abbrechen')
        cancel_layers()
        inventory()
    assert ui.fresh()['inventory']['record_count'] == 2000
    # Save the test comparison through native name input for planned-list data.
    cancel_layers()
    settings()
    action('Vergleich speichern unter')
    s = ui.fresh()
    tap(s['persistence']['name_input']['rect'], s, 'Testvergleichsname')
    wait(lambda s: s['persistence']['name_input']['focus'], 'Name focus missing')
    ui.adb('shell', 'input', 'text', 'CI-Selektor-2C3')
    wait(
        lambda s: s['persistence']['name_input']['text'] == 'CI-Selektor-2C3',
        'Name not entered',
    )
    ui.adb('shell', 'input', 'keyevent', '4')
    action('Speichern')
    wait(lambda s: bool(s['persistence']['records']), 'Named test comparison missing')
    cancel_layers()
    inventory()
    action('Module')
    action('Aktive Stücke')
    s = wait(
        lambda s: s.get('modal') and any(row.get('rect') for row in s['modal']['rows']),
        'Module rows missing',
    )
    identifier = next(row['id'] for row in s['modal']['rows'] if row.get('rect'))
    ns['select_id'](identifier)
    action('Zuordnungen')
    started_seq = ui.fresh()['performance_probe']['journal_seq']
    action('Geplant in')
    s = wait(
        lambda s: s.get('modal') and any(row.get('rect') for row in s['modal']['rows']),
        'Assignment character rows missing',
    )
    boundaries.append(
        {
            'selector': 'Zuordnung / Charakter',
            'start_seq': started_seq,
            'end_seq': s['performance_probe']['journal_seq'],
        }
    )
    # Choosing a character opens the planned-build list without saving a plan.
    started_seq = s['performance_probe']['journal_seq']
    character = next(row['id'] for row in s['modal']['rows'] if row.get('rect'))
    ns['select_id'](character)
    s = wait(
        lambda s: (
            (s.get('modal') or {}).get('title') == 'Gespeicherten Vergleich wählen'
            and any(row.get('rect') for row in s['modal']['rows'])
        ),
        'Planned comparison rows missing',
    )
    boundaries.append(
        {
            'selector': 'Zuordnung / gespeicherter Vergleich',
            'start_seq': started_seq,
            'end_seq': s['performance_probe']['journal_seq'],
        }
    )
    cancel_layers()
    inventory()
    action('Module')
    action('Aktive Stücke')
    wait(
        lambda s: s.get('modal') and any(row.get('rect') for row in s['modal']['rows']),
        'Equipped module rows missing',
    )
    ns['select_id'](identifier)
    action('Zuordnungen')
    started_seq = ui.fresh()['performance_probe']['journal_seq']
    action('Ausgerüstet bei')
    s = wait(
        lambda s: s.get('modal') and any(row.get('rect') for row in s['modal']['rows']),
        'Equipped character rows missing',
    )
    boundaries.append(
        {
            'selector': 'Zuordnung / Charakter (ausgerüstet)',
            'start_seq': started_seq,
            'end_seq': s['performance_probe']['journal_seq'],
        }
    )
    ns['select_id'](character)
    wait(
        lambda s: s['inventory']['record_count'] == 2001,
        'Equipped synthetic assignment not saved',
    )
    cancel_layers()
    inventory()
    action('Module')
    action('Aktive Stücke')
    wait(
        lambda s: s.get('modal') and any(row.get('rect') for row in s['modal']['rows']),
        'Assigned module rows missing',
    )
    ns['select_id'](identifier)
    action('Zuordnungen')
    character_name = next(
        row['CharacterName']
        for row in catalog['Characters']
        if row['CharacterID'] == character
    )
    action('Ausgerüstet bei ' + character_name)
    started_seq = ui.fresh()['performance_probe']['journal_seq']
    action('Erwachen-Stufe:')
    s = wait(
        lambda s: s.get('modal') and any(row.get('rect') for row in s['modal']['rows']),
        'Awakening rows missing',
    )
    boundaries.append(
        {
            'selector': 'Zuordnung / Erwachen',
            'start_seq': started_seq,
            'end_seq': s['performance_probe']['journal_seq'],
        }
    )
    ns['select_id'](None)
    cancel_layers()
    time.sleep(3.2)  # Existing background journal flush; no app mutation.
    from native_journal import read_journal

    boundaries.merge(read_journal(PKG, ui.out))
    events = [boundaries.events[key] for key in sorted(boundaries.events)]
    assert events, 'No persisted app journal for latency evidence'
    (ui.out / 'journal_capture_index.json').write_text(
        json.dumps(
            {
                'session': boundaries.session,
                'snapshots': boundaries.snapshots,
                'unique_events': len(events),
                'includes_final_root_transfer': True,
            },
            ensure_ascii=False,
            indent=2,
        )
        + '\n',
        encoding='utf-8',
        newline='\n',
    )
    measurements = []
    for boundary in boundaries:
        actual = [
            e
            for e in events
            if boundary['start_seq'] < e.get('seq', 0) <= boundary['end_seq']
            and e.get('operation')
            in ('touch_to_action_frame', 'selector_total_first_frame')
        ]
        required = boundary.get('required_operation', 'selector_total_first_frame')
        assert any(e.get('operation') == required for e in actual), boundary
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
