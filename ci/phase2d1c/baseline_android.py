"""CI-only moved-finger system-cancel counterprobe of the original APK."""

import json
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback

assert os.environ.get('GITHUB_ACTIONS') == 'true'
BASE = '5f5cf8e2c5ff10c865fa8215163c53ed72f06811'
root = Path.cwd()
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip() == BASE
sys.path.insert(0, str(root / 'tools'))
source = root / 'tools/d1_console_android.py'
text = source.read_text(encoding='utf-8')
prefix, rest = text.split('\ntry:\n', 1)
prefix = prefix.replace('build/d1_console_android', 'build/d1c_baseline_android')
ns = {'__file__': str(source), '__name__': '_unchanged_d1b_android'}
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
        time.sleep(0.2)
        after = screen_resume()
    assert not any('UP' in v['command'] for v in sequence[begin:]), (
        'Invalid test: UP injected before system cancel'
    )
    raw_after = saved_bytes(after['console']['plan'])
    changed = after['console']['plan']['placements'] != before['placements']
    import hashlib

    (ui.out / (kind + '_plan_before.json')).write_bytes(raw_before)
    (ui.out / (kind + '_plan_after.json')).write_bytes(raw_after)
    observations.append(
        {
            'case': kind,
            'raw_contract_result': 'FAIL_UNINTENDED_COMMIT'
            if changed
            else 'PASS_UNCHANGED',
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


try:
    bootstrap = rest.split("    assert s['console']['board']", 1)[0]
    exec(
        compile(
            'try:\n' + bootstrap + 'except Exception:\n    raise\n', str(source), 'exec'
        ),
        ns,
    )
    state = ns['s']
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
    row = next(r for r in state['console']['rows'] if 'Waagerecht 2' in r['name'])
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
    time.sleep(0.2)
    screen_resume(require_console=False)
    state = ui.fresh()
    if not state.get('console'):
        action('Abbrechen')
        state = wait(
            lambda s: bool(s.get('console')), 'Untriggered confirmation did not return'
        )
    raw_after = saved_bytes(state['console']['plan'])
    assert not any('UP' in v['command'] for v in sequence[begin:])
    observations.append(
        {
            'case': 'HELD_CLEAR_CONFIRMATION_SCREEN_OFF',
            'raw_contract_result': 'FAIL_TRIGGERED_ON_CANCEL'
            if state['console']['plan']['placements'] != before['placements']
            else 'PASS_NOT_TRIGGERED',
            'before': before,
            'after': state['console']['plan'],
            'file_changed': raw_before != raw_after,
            'no_prior_up': True,
        }
    )
    assert any(
        v['raw_contract_result'] == 'FAIL_UNINTENDED_COMMIT' for v in observations
    ), 'D1C_M01_NOT_REPRODUCED: no product fix allowed'
except Exception:
    failure = traceback.format_exc()
finally:
    (ui.out / 'BASELINE_SYSTEM_CANCEL.json').write_text(
        json.dumps(
            {
                'status': 'PASS_EXPECTED_OLD_SYSTEM_CANCEL_FAILURE'
                if failure is None
                else 'STOP_BASELINE_NOT_CONFIRMED',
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
    except Exception as diagnostic:
        (ui.out / 'diagnostic_error.txt').write_text(
            str(diagnostic), encoding='utf-8', newline='\n'
        )
assert failure is None, failure
