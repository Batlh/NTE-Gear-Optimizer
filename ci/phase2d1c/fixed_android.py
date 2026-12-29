"""CI-only moved-finger system-cancel regression of the source-bound corrected APK."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback

assert os.environ.get('GITHUB_ACTIONS') == 'true'
BASE = os.environ['GITHUB_SHA']
root = Path.cwd()
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip() == BASE
sys.path.insert(0, str(root / 'tools'))
source = root / 'tools/d1_console_android.py'
text = source.read_text(encoding='utf-8')
prefix, rest = text.split('\ntry:\n', 1)
prefix = prefix.replace('build/d1_console_android', 'build/d1c_fixed_android')
# The original console suite precedes this additive suite in the full job.
# Preserve its installation evidence; the shared installer deliberately refuses
# to overwrite an existing output directory and must still run all checks.
prior_install = root / 'build/a10_emulator_install'
if prior_install.exists():
    revision = 1
    while (root / f'build/d1c_prior_emulator_install_REV_{revision}').exists():
        revision += 1
    prior_install.rename(root / f'build/d1c_prior_emulator_install_REV_{revision}')
ns = {'__file__': str(source), '__name__': '_d1c_fixed_android'}
exec(compile(prefix, str(source), 'exec'), ns)
ui, wait, launch, action, point, cell, capture = [
    ns[k] for k in ['ui', 'wait', 'launch', 'action', 'point', 'cell', 'capture']
]
PKG = ns['PKG']
sequence = []
observations = []
failure = None


def native(*args):
    sequence.append(
        {'index': len(sequence), 'command': list(args), 'monotonic': time.monotonic()}
    )
    return ui.adb(*args)


def objects(value):
    if isinstance(value, dict):
        yield value
        for v in value.values():
            yield from objects(v)
    elif isinstance(value, list):
        for v in value:
            yield from objects(v)


def saved_bytes(plan):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        raw = subprocess.check_output(
            [
                'adb',
                'exec-out',
                'run-as',
                PKG,
                'cat',
                ns['directory'] + '/console_plans.json',
            ]
        )
        if any(
            v.get('id') == plan['id'] and v.get('placements') == plan['placements']
            for v in objects(json.loads(raw))
        ):
            return raw
        time.sleep(0.1)
    raise AssertionError(
        'Precondition: actual saved console file does not match the visible plan'
    )


def wait_screen_asleep():
    # A rapid POWER/OFF/POWER pair can wake the device before Android ever
    # dispatches a real screen-off/focus cancellation. Observe the OS state,
    # never inject UP, never replace the drag/cancel assertions with a delay.
    deadline = time.monotonic() + 15
    samples = []
    while True:
        raw = ui.adb('shell', 'dumpsys', 'power')
        import re

        states = re.findall(r'mWakefulness=(\w+)', raw)
        samples.append({'monotonic': time.monotonic(), 'wakefulness': states})
        path = ui.out / ('screen_off_witness_' + str(len(sequence)) + '.json')
        path.write_text(
            json.dumps(samples, indent=2) + '\n', encoding='utf-8', newline='\n'
        )
        if states and all(value in ('Asleep', 'Dozing') for value in states):
            return
        assert time.monotonic() < deadline, (
            'TEST_PRECONDITION: actual OS screen-off was not observed'
        )
        time.sleep(0.05)


def screen_resume(require_console=True):
    native('shell', 'input', 'keyevent', '26')
    native('shell', 'input', 'keyevent', '82')
    launch()
    return (
        wait(lambda s: bool(s.get('console')), 'Console not resumed')
        if require_console
        else ui.fresh()
    )


def moved_cancel(kind, state):
    before = state['console']['plan']
    raw_before = saved_bytes(before)
    piece = before['placements'][0]
    start = cell(state, piece['row'], piece['column'])
    destination = cell(state, piece['row'] + 1, piece['column'])
    unit = state['console']['board'][2] / 5
    assert abs(destination[1] - start[1]) >= unit - 2
    begin = len(sequence)
    native('shell', 'input', 'motionevent', 'DOWN', *map(str, start))
    # Confirm the real DOWN has reached SDL before continuing the gesture.
    # This is test preparation, never a delayed product cancellation fix.
    down_state = wait(
        lambda s: bool(s.get('motions')) and s['motions'][-1]['event'] == 'begin',
        'Native DOWN did not reach SDL',
    )
    (ui.out / (kind + '_down_state.json')).write_text(
        json.dumps(down_state, indent=2) + '\n', encoding='utf-8', newline='\n'
    )
    for step in range(1, 13):
        x = round(start[0] + (destination[0] - start[0]) * step / 12)
        y = round(start[1] + (destination[1] - start[1]) * step / 12)
        native('shell', 'input', 'motionevent', 'MOVE', str(x), str(y))
        time.sleep(0.03)
    moving = wait(
        lambda s: bool(s['console']['dragging']), 'Actual moved drag did not start'
    )
    assert moving['console']['plan'] == before, 'Plan changed before release/cancel'
    capture('moving_before_' + kind)
    if kind == 'HOME':
        native('shell', 'input', 'keyevent', '3')
        launch()
        after = wait(
            lambda s: bool(s.get('console')), 'Console not restored after Home'
        )
    else:
        native('shell', 'input', 'keyevent', '26')
        wait_screen_asleep()
        after = screen_resume()
    assert not any('UP' in v['command'] for v in sequence[begin:]), (
        'Invalid test: UP injected before system cancel'
    )
    raw_after = saved_bytes(after['console']['plan'])
    changed = after['console']['plan']['placements'] != before['placements']
    assert not changed and raw_after == raw_before, (
        kind,
        'Cancelled grid drag changed model or saved bytes',
    )
    import hashlib

    (ui.out / (kind + '_plan_before.json')).write_bytes(raw_before)
    (ui.out / (kind + '_plan_after.json')).write_bytes(raw_after)
    observations.append(
        {
            'case': kind,
            'raw_contract_result': 'PASS_UNCHANGED',
            'moved_at_least_one_field': True,
            'no_prior_up': True,
            'before': before,
            'after': after['console']['plan'],
            'before_file_sha256': hashlib.sha256(raw_before).hexdigest(),
            'after_file_sha256': hashlib.sha256(raw_after).hexdigest(),
            'file_changed': raw_before != raw_after,
        }
    )
    capture('resumed_after_' + kind)
    return after


def list_cancel(kind, state):
    before = state['console']['plan']
    raw_before = saved_bytes(before)
    identifier = next(
        r['id']
        for r in state['console']['rows']
        if r['id'] not in {p['item_id'] for p in before['placements']}
        and ns['fixture_shape_name'](r) == 'Waagerecht 2'
    )
    start, state = ns['visible_list_point'](identifier)
    target = cell(state, 2, 3)
    target = (
        target[0],
        round(
            target[1]
            + state['console']['board'][2] / 10
            + 48 * state['inventory']['metrics']['density']
        ),
    )
    begin = len(sequence)
    native('shell', 'input', 'motionevent', 'DOWN', *map(str, start))
    wait(lambda s: s['console']['dragging'], 'List hold did not activate original drag')
    for step in range(1, 13):
        native(
            'shell',
            'input',
            'motionevent',
            'MOVE',
            str(round(start[0] + (target[0] - start[0]) * step / 12)),
            str(round(start[1] + (target[1] - start[1]) * step / 12)),
        )
        time.sleep(0.025)
    state = wait(lambda s: s['console']['dragging'], 'Moved list drag not active')
    capture('list_moving_before_' + kind)
    if kind == 'HOME':
        native('shell', 'input', 'keyevent', '3')
        launch()
        state = wait(
            lambda s: bool(s.get('console')), 'Console did not resume after list/Home'
        )
    else:
        native('shell', 'input', 'keyevent', '26')
        wait_screen_asleep()
        state = screen_resume()
    assert not any('UP' in v['command'] for v in sequence[begin:])
    raw_after = saved_bytes(before)
    assert state['console']['plan'] == before and raw_after == raw_before
    assert not state['console']['dragging']
    (ui.out / ('LIST_' + kind + '_plan_before.json')).write_bytes(raw_before)
    (ui.out / ('LIST_' + kind + '_plan_after.json')).write_bytes(raw_after)
    observations.append(
        {
            'case': 'LIST_' + kind,
            'before_file_sha256': hashlib.sha256(raw_before).hexdigest(),
            'after_file_sha256': hashlib.sha256(raw_after).hexdigest(),
            'raw_contract_result': 'PASS_UNCHANGED',
            'no_prior_up': True,
            'file_unchanged': True,
        }
    )
    capture('list_resumed_' + kind)
    return state


try:
    bootstrap = rest.split("    assert s['console']['board']", 1)[0]
    exec(
        compile(
            'try:\n' + bootstrap + 'except Exception:\n    raise\n', str(source), 'exec'
        ),
        ns,
    )
    state = ns['s']
    assert state['native_touch_cancel'] == 'INSTALLED', state['native_touch_cancel']
    native(
        'shell',
        'am',
        'start',
        '-n',
        ns['ACTIVITY'],
        '--ez',
        'nte_ci_test',
        'true',
        '--ez',
        'nte_ci_pause_snapshot',
        'false',
    )
    state = wait(
        lambda s: s.get('performance_probe', {}).get('ci_snapshot_pause') is False,
        'CI observation still deferred during gestures',
    )
    ns['tap'](state['console']['config'], state, 'Type setup')
    action('Typ 2')
    state = ui.fresh()
    row = next(
        r
        for r in state['console']['rows']
        if ns['fixture_shape_name'](r) == 'Waagerecht 2'
    )
    start, state = ns['visible_list_point'](row['id'])
    native('shell', 'input', 'tap', *map(str, start))
    state = wait(
        lambda s: s['console']['selected'] == row['id'], 'Visible module not selected'
    )
    native('shell', 'input', 'tap', *map(str, cell(state, 2, 1)))
    state = wait(
        lambda s: len(s['console']['plan']['placements']) == 1,
        'Real tap placement did not finish',
    )
    state = moved_cancel('HOME', state)
    state = moved_cancel('SCREEN_OFF', state)
    # Same error class: a genuinely held confirmation button, no injected UP.
    before = state['console']['plan']
    raw_before = saved_bytes(before)
    ns['tap'](state['console']['plan_actions'], state, 'Plan actions')
    action('Alles leeren')
    state = ui.fresh()
    rect = state['debug']['buttons']['Leeren bestätigen']
    begin = len(sequence)
    native('shell', 'input', 'motionevent', 'DOWN', *map(str, point(rect, state)))
    time.sleep(0.2)
    native('shell', 'input', 'keyevent', '26')
    wait_screen_asleep()
    screen_resume(require_console=False)
    state = ui.fresh()
    if not state.get('console'):
        action('Abbrechen')
        state = wait(
            lambda s: bool(s.get('console')), 'Untriggered confirmation did not return'
        )
    raw_after = saved_bytes(state['console']['plan'])
    (ui.out / 'HELD_CONFIRM_plan_before.json').write_bytes(raw_before)
    (ui.out / 'HELD_CONFIRM_plan_after.json').write_bytes(raw_after)
    assert not any('UP' in v['command'] for v in sequence[begin:])
    observations.append(
        {
            'case': 'HELD_CLEAR_CONFIRMATION_SCREEN_OFF',
            'before_file_sha256': hashlib.sha256(raw_before).hexdigest(),
            'after_file_sha256': hashlib.sha256(raw_after).hexdigest(),
            'raw_contract_result': 'FAIL_TRIGGERED_ON_CANCEL'
            if state['console']['plan']['placements'] != before['placements']
            else 'PASS_NOT_TRIGGERED',
            'before': before,
            'after': state['console']['plan'],
            'file_changed': raw_before != raw_after,
            'no_prior_up': True,
        }
    )
    assert all(v['raw_contract_result'].startswith('PASS_') for v in observations), (
        observations
    )
    assert raw_after == raw_before, 'Held confirmation changed saved plan bytes'
    state = list_cancel('HOME', state)
    state = list_cancel('SCREEN_OFF', state)
    # A subsequent genuine UP is still an immediate normal commit, not CANCEL.
    start = cell(state, 2, 1)
    target = cell(state, 3, 1)
    native('shell', 'input', 'motionevent', 'DOWN', *map(str, start))
    wait(lambda s: s['motions'][-1]['event'] == 'begin', 'Normal DOWN not observed')
    for step in range(1, 13):
        native(
            'shell',
            'input',
            'motionevent',
            'MOVE',
            str(start[0]),
            str(round(start[1] + (target[1] - start[1]) * step / 12)),
        )
        time.sleep(0.025)
    wait(lambda s: s['console']['dragging'], 'Normal drag did not start')
    native('shell', 'input', 'motionevent', 'UP', *map(str, target))
    state = wait(
        lambda s: s['console']['plan']['placements'][0]['row'] == 3,
        'Normal UP did not commit',
    )
    observations.append(
        {
            'case': 'NORMAL_UP_AFTER_CANCEL',
            'raw_contract_result': 'PASS_NORMAL_COMMIT',
            'row': 3,
        }
    )
    # Native Back and repeat tap must clear the actual row text immediately.
    identifier = next(
        r['id']
        for r in state['console']['rows']
        if r['id'] not in {p['item_id'] for p in state['console']['plan']['placements']}
    )
    start, state = ns['visible_list_point'](identifier)
    native('shell', 'input', 'tap', *map(str, start))
    state = wait(
        lambda s: s['console']['selected'] == identifier, 'Select before native Back'
    )
    native('shell', 'input', 'keyevent', '4')
    state = wait(
        lambda s: bool(s.get('console')) and s['console']['selected'] is None,
        'Native Back did not end selection',
    )
    assert all('Gewählt' not in r['name'] for r in state['console']['rows'])
    capture('selection_after_native_back')
    start, state = ns['visible_list_point'](identifier)
    native('shell', 'input', 'tap', *map(str, start))
    wait(lambda s: s['console']['selected'] == identifier, 'Select before repeat tap')
    native('shell', 'input', 'tap', *map(str, start))
    state = wait(
        lambda s: s['console']['selected'] is None, 'Repeat tap did not deselect'
    )
    assert all('Gewählt' not in r['name'] for r in state['console']['rows'])
    observations.append(
        {
            'case': 'NATIVE_BACK_AND_REPEAT_TAP_CLEAR_SELECTION',
            'raw_contract_result': 'PASS_NO_SELECTED_ROW_MARKERS',
        }
    )
    capture('selection_after_repeat_tap')
    # Read the existing asynchronous journal after all real gestures; do not
    # add runtime probes or claim a timing pass from this correctness run.
    ui.collect_private_debug()
    records = []
    for path in (ui.out / 'private_debug').glob('events_*.jsonl'):
        records.extend(
            json.loads(line)
            for line in path.read_text(encoding='utf-8').splitlines()
            if line.strip()
        )
    installed = [
        r
        for r in records
        if r.get('event') == 'native_touch_cancel_install'
        and r.get('status') == 'INSTALLED'
    ]
    assert installed, 'Native interception installation event missing'
    session = max(installed, key=lambda r: r['utc'])['session']
    cancelled = {
        r['seq']: r
        for r in records
        if r.get('event') == 'native_touch_cancel' and r.get('session') == session
    }
    # Home + held confirmation were the two actual old failures. Other
    # system paths can also terminate through on_pause on a given Android
    # build; all five still require unchanged model and saved plan bytes.
    assert len(cancelled) >= 2, (
        'Native interception evidence missing for the old reproduced failures',
        len(cancelled),
    )
    (ui.out / 'NATIVE_CANCEL_JOURNAL_PROOF.json').write_text(
        json.dumps(
            {
                'session': session,
                'installed': installed,
                'cancellations': [cancelled[k] for k in sorted(cancelled)],
            },
            indent=2,
        )
        + '\n',
        encoding='utf-8',
        newline='\n',
    )
except Exception:
    failure = traceback.format_exc()
finally:
    (ui.out / 'FIXED_SYSTEM_CANCEL.json').write_text(
        json.dumps(
            {
                'status': 'PASS_ALL_SYSTEM_CANCEL_CASES'
                if failure is None
                else 'FAIL_NATIVE_CORRECTION',
                'source_head': BASE,
                'driver_head': os.environ['GITHUB_SHA'],
                'observations': observations,
                'injected_sequence': sequence,
                'failure': failure,
            },
            indent=2,
        )
        + '\n',
        encoding='utf-8',
        newline='\n',
    )
    try:
        (ui.out / 'app.log').write_text(ui.app_logs(), encoding='utf-8', newline='\n')
        capture('final_old_state')
        ui.collect_private_debug()
    except Exception as diagnostic:
        (ui.out / 'diagnostic_error.txt').write_text(
            str(diagnostic), encoding='utf-8', newline='\n'
        )
assert failure is None, failure
