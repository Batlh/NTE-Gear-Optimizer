"""CI-only ADB pointer gestures against the exact built x86 application."""

import json, os, subprocess, sys, time, traceback, shlex
from pathlib import Path

assert os.environ.get('GITHUB_ACTIONS') == 'true'
source = Path(__file__).with_name('c1_storage_android.py')
prefix = (
    source.read_text(encoding='utf-8')
    .split('\ntry:\n')[0]
    .replace('build/c1_storage_android', 'build/d1_console_android')
)
ns = {'__file__': str(source), '__name__': '_d1_android_helpers'}
exec(compile(prefix, str(source), 'exec'), ns)
ui, PKG, ACTIVITY, wait, action, settings, tap = [
    ns[k] for k in ['ui', 'PKG', 'ACTIVITY', 'wait', 'action', 'settings', 'tap']
]
from d1_prepare_fixture import prepare

checks = []
failure = None


def launch():
    ui.adb(
        'shell',
        'am',
        'start',
        '-n',
        ACTIVITY,
        '--ez',
        'nte_ci_test',
        'true',
        '--ez',
        'nte_a3_cause',
        'true',
        '--ez',
        'nte_ci_frame_profiling',
        'true',
    )
    return wait(lambda s: 'console_data_dir' in s, 'App console probe unavailable', 90)


def capture(name):
    (ui.out / (name + '.png')).write_bytes(
        subprocess.check_output(['adb', 'exec-out', 'screencap', '-p'])
    )
    (ui.out / (name + '.json')).write_text(
        json.dumps(ui.fresh(), indent=2), encoding='utf-8', newline='\n'
    )


def point(rect, s):
    x, y, w, h = ui.screen_rect(rect, s)
    return round(x + w / 2), round(y + h / 2)


def cell(s, row, col):
    x, y, w, h = s['console']['board']
    unit = w / 5
    return point([x + (col - 1) * unit, y + (5 - row) * unit, unit, unit], s)


def drag(start, target):
    # Separate Android InputConnection-independent physical pointer actions.
    ui.adb('shell', 'input', 'motionevent', 'DOWN', str(start[0]), str(start[1]))
    time.sleep(0.45)
    for i in range(1, 13):
        x = round(start[0] + (target[0] - start[0]) * i / 12)
        y = round(start[1] + (target[1] - start[1]) * i / 12)
        ui.adb('shell', 'input', 'motionevent', 'MOVE', str(x), str(y))
        time.sleep(0.025)
    ui.adb('shell', 'input', 'motionevent', 'UP', str(target[0]), str(target[1]))
    return ui.fresh()


try:
    ns['prepare_locale']()
    subprocess.run([sys.executable, 'tools/a10_install_emulator.py'], check=True)
    s = launch()
    directory = s['console_data_dir']
    assert (
        PKG in directory
        and '..' not in directory
        and directory.startswith(('/data/', '/storage/'))
    )
    ui.adb('shell', 'am', 'force-stop', PKG)
    data = ui.out / 'synthetic_app_data'
    data.mkdir()
    prepare(data)
    for p in data.rglob('*'):
        if not p.is_file():
            continue
        relative = p.relative_to(data).as_posix()
        target = directory + '/' + relative
        ui.adb('shell', 'run-as', PKG, 'mkdir', '-p', str(Path(target).parent))
        subprocess.run(
            [
                'adb',
                'exec-in',
                'run-as',
                PKG,
                'sh',
                '-c',
                'cat > ' + shlex.quote(target),
            ],
            input=p.read_bytes(),
            check=True,
        )
    s = launch()
    settings()
    action('Inventar')
    s = wait(
        lambda s: s['inventory']['record_count'] == 2000,
        'Synthetic inventory did not load',
        90,
    )
    action('Konsole planen')
    s = wait(
        lambda s: bool(s.get('console')) and s['console']['rows'], 'Console not visible'
    )
    assert s['console']['board'][2] / 5 / s['inventory']['metrics']['density'] >= 47.99
    for number in range(1, 5):
        tap(s['console']['config'], s, 'Console setup')
        action('Typ ' + str(number))
        s = wait(
            lambda s: (
                bool(s.get('console'))
                and s['console']['plan']['mask_id'].endswith(str(number))
            ),
            'Console type selection',
        )
        capture('type_' + str(number))
    tap(s['console']['config'], s, 'Console setup')
    action('Typ 2')
    s = ui.fresh()
    row = next(r for r in s['console']['rows'] if 'Waagerecht 2' in r['name'])
    identifier = row['id']
    tap(row['rect'], s, 'Choose module')
    s = wait(
        lambda s: s['console']['selected'] == identifier, 'Tap selection not observed'
    )
    target = cell(s, 2, 1)
    ui.adb('shell', 'input', 'tap', *map(str, target))
    s = wait(
        lambda s: len(s['console']['plan']['placements']) == 1, 'Tap placement failed'
    )
    checks.append({'name': 'ANDROID_TAP_PLACE', 'status': 'PASS'})
    start = cell(s, 2, 1)
    x, y = cell(s, 4, 3)
    density = s['inventory']['metrics']['density']
    # screen y points down; the native-shape ghost is above the finger.
    target = (x, round(y + (24 + 48) * density))
    s = drag(start, target)
    placed = s['console']['plan']['placements'][0]
    assert (placed['row'], placed['column']) == (4, 3), placed
    checks.append({'name': 'ANDROID_DRAG_EXISTING', 'status': 'PASS'})
    capture('drag_result')
    second = next(r for r in s['console']['rows'] if r['id'] != identifier)
    start = point(second['rect'], s)
    previous = s['console']['plan']
    s = drag(start, (1070, 10))
    assert s['console']['plan'] == previous
    checks.append({'name': 'ANDROID_REJECTED_DROP_PRESERVES_PLAN', 'status': 'PASS'})
    capture('rejected')

    # Full second placement through a real list hold, not a direct callback.
    s = ui.fresh()
    second = next(
        r
        for r in s['console']['rows']
        if r['id'] != identifier and 'Waagerecht 2' in r['name']
    )
    x, y = cell(s, 2, 1)
    s = drag(point(second['rect'], s), (x, round(y + (24 + 48) * density)))
    assert len(s['console']['plan']['placements']) == 2
    checks.append({'name': 'ANDROID_DRAG_FROM_LIST_ACCEPTED', 'status': 'PASS'})
    previous = s['console']['plan']
    # Real background transition during a held drag must cancel, no mutation.
    s = ui.fresh()
    row = next(r for r in s['console']['rows'] if r['id'] != identifier)
    x, y = point(row['rect'], s)
    ui.adb('shell', 'input', 'motionevent', 'DOWN', str(x), str(y))
    time.sleep(0.5)
    ui.adb('shell', 'input', 'keyevent', '3')
    time.sleep(0.3)
    ui.adb('shell', 'input', 'motionevent', 'UP', str(x), str(y))
    s = launch()
    s = wait(lambda s: bool(s.get('console')), 'Console did not survive background')
    assert not s['console']['dragging'] and s['console']['plan'] == previous
    checks.append({'name': 'ANDROID_BACKGROUND_CANCEL', 'status': 'PASS'})
    # Back cancels selection first, without leaving the editor.
    row = s['console']['rows'][0]
    tap(row['rect'], s, 'Select for Back')
    s = ui.fresh()
    assert s['console']['selected']
    ui.adb('shell', 'input', 'keyevent', '4')
    s = ui.fresh()
    assert s['console'] and s['console']['selected'] is None
    checks.append({'name': 'ANDROID_BACK_CANCELS_SELECTION', 'status': 'PASS'})
    # Separate real scroll gestures; raw profiles from the existing diagnostics.
    profiles = []
    for reverse in [False, True, False, True]:
        previous_ids = {g['touch_id'] for g in s['performance_probe']['gestures']}
        ui.swipe(s['console']['list'], s, reverse=reverse)
        s = wait(
            lambda s: (
                not s['performance_probe']['scroll_active']
                and s['performance_probe']['active_contacts'] == 0
            ),
            'Console scroll did not settle',
            30,
        )
        measured = [
            g
            for g in s['performance_probe']['gestures']
            if g['touch_id'] not in previous_ids and g['scroll'] == 'console_modules'
        ]
        assert measured, 'No actual console scroll timing evidence'
        assert all(g.get('frame_profile', {}).get('rows') for g in measured), (
            'Raw frame rows missing'
        )
        profiles.extend(measured)
    (ui.out / 'profile_states.json').write_text(
        json.dumps({'profiles': profiles, 'last_state': s}, indent=2),
        encoding='utf-8',
        newline='\n',
    )
    capture('console_2000')
    # Reopen private file without touching inventory/comparison inputs.
    saved = s['console']['plan']
    ui.adb('shell', 'am', 'force-stop', PKG)
    # Read only this isolated emulator's existing offline journal, after the
    # process stopped so no writer races. No measurement/screenshot during a
    # gesture, no new app telemetry, no local device access.
    log_dir = 'files/nte_debug/logs'
    names = ui.adb('shell', 'run-as', PKG, 'ls', log_dir).splitlines()
    console_events = []
    for name in names:
        if (
            name.startswith('events_')
            and name.endswith('.jsonl')
            and name[7:-6].isdigit()
        ):
            raw = ui.adb('exec-out', 'run-as', PKG, 'cat', log_dir + '/' + name)
            for line in raw.splitlines():
                if not line.strip():
                    continue
                event = json.loads(line)
                if (
                    event.get('event', '').startswith('console_')
                    or event.get('event') == 'performance'
                    and event.get('operation', '').startswith('console_')
                ):
                    console_events.append(event)
    console_events.sort(key=lambda row: (row.get('utc', ''), row.get('seq', 0)))
    latencies = [
        row['duration_ms']
        for row in console_events
        if row.get('event') == 'performance'
        and row.get('operation') == 'console_action_first_frame'
    ]
    assert len(latencies) >= 4, 'Incomplete Android action first-frame evidence'
    (ui.out / 'console_journal_events.json').write_text(
        json.dumps(console_events, indent=2) + '\n',
        encoding='utf-8',
        newline='\n',
    )
    (ui.out / 'action_latency_measurement.json').write_text(
        json.dumps(
            {
                'scope': 'Original retained console_action_first_frame events; Window.on_flip proxy, not physical display presentation.',
                'samples_ms': latencies,
                'max_ms': max(latencies),
                'goal_under_100ms': 'PASS' if max(latencies) < 100 else 'OPEN_NOT_MET',
            },
            indent=2,
        )
        + '\n',
        encoding='utf-8',
        newline='\n',
    )
    launch()
    settings()
    action('Inventar')
    action('Konsole planen')
    s = wait(lambda s: bool(s.get('console')), 'Saved console missing')
    assert s['console']['plan'] == saved
    checks.append({'name': 'ANDROID_AUTOSAVE_REOPEN', 'status': 'PASS'})
except Exception:
    failure = traceback.format_exc()
finally:
    (ui.out / 'result.json').write_text(
        json.dumps(
            {
                'status': 'FAIL' if failure else 'PASS',
                'failure': failure,
                'checks': checks,
            },
            indent=2,
        ),
        encoding='utf-8',
        newline='\n',
    )
    try:
        (ui.out / 'app.log').write_text(ui.app_logs(), encoding='utf-8', newline='\n')
        capture('final')
    except Exception as diagnostic:
        (ui.out / 'diagnostic_error.txt').write_text(
            str(diagnostic), encoding='utf-8', newline='\n'
        )
assert failure is None, failure
