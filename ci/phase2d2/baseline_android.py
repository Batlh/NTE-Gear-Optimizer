"""CI-only H01 counterprobe: unchanged runtime and real Android key events."""

import json, os, sys, traceback, time
from pathlib import Path

assert os.environ.get('GITHUB_ACTIONS') == 'true'
root = Path.cwd()
sys.path.insert(0, str(root / 'tools'))
source = root / 'tools/d1_console_android.py'
prefix, rest = source.read_text(encoding='utf-8').split('\ntry:\n', 1)
prefix = prefix.replace('build/d1_console_android', 'build/d2_old_rename')
ns = {'__file__': str(source), '__name__': '_d2_old_android'}
exec(compile(prefix, str(source), 'exec'), ns)
ui = ns['ui']
result = {'status': 'PROBE_NOT_COMPLETED'}
try:
    bootstrap = rest.split("    assert s['console']['board']", 1)[0]
    exec(
        compile(
            'try:\n' + bootstrap + 'except Exception:\n    raise\n', str(source), 'exec'
        ),
        ns,
    )
    state = ns['s']
    original = state['console']['plan']['name']
    ns['tap'](state['console']['plan_actions'], state, 'Plan actions')
    ns['action']('Umbenennen')
    state = ns['wait'](
        lambda s: bool(s['persistence']['name_input']), 'Rename field unavailable'
    )
    ui.tap(state['persistence']['name_input']['rect'], state)
    ns['wait'](
        lambda s: s['persistence']['name_input']['focus'], 'Rename field not focused'
    )
    commands = (
        [['shell', 'input', 'keyevent', '123']]
        + [['shell', 'input', 'keyevent', '67'] for _ in original]
        + [['shell', 'input', 'text', 'D2_RENAME_PROBE']]
    )
    for command in commands:
        ui.adb(*command)
    time.sleep(0.8)
    state = ui.fresh()
    visible = state['persistence']['name_input']['text']
    ui.adb('shell', 'input', 'keyevent', '4')
    ns['action']('Übernehmen')
    state = ns['wait'](lambda s: bool(s.get('console')), 'Console did not return')
    lost = visible != 'D2_RENAME_PROBE' and state['console']['plan']['name'] == original
    result = {
        'status': 'PASS_EXPECTED_H01_LOST_NATIVE_INPUT'
        if lost
        else 'STOP_H01_NOT_REPRODUCED',
        'actual_keyboard_commands': commands,
        'visible_length': len(visible),
        'old_name_retained': state['console']['plan']['name'] == original,
        'source_head': os.popen('git rev-parse HEAD').read().strip(),
        'no_widget_text_assignment': True,
    }
    ns['capture']('after_native_rename')
except Exception:
    result = {
        'status': 'PROBE_SETUP_OR_EXECUTION_FAILED',
        'traceback': traceback.format_exc(),
    }
finally:
    (ui.out / 'H01_COUNTERPROBE.json').write_text(
        json.dumps(result, indent=2) + '\n', encoding='utf-8', newline='\n'
    )
assert result['status'] == 'PASS_EXPECTED_H01_LOST_NATIVE_INPUT', result
