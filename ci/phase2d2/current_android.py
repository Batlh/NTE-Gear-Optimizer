"""CI emulator only: actual keyboard, InputConnection, documents and reports."""

import os, sys, json, time, traceback, subprocess, base64, uuid
from pathlib import Path

assert os.environ.get('GITHUB_ACTIONS') == 'true'
root = Path.cwd()
sys.path.insert(0, str(root / 'tools'))
prior = root / 'build/a10_emulator_install'
if prior.exists():
    index = 1
    while (root / f'build/d2_prior_emulator_install_REV_{index}').exists():
        index += 1
    prior.rename(root / f'build/d2_prior_emulator_install_REV_{index}')
source = root / 'tools/d1_console_android.py'
prefix, rest = source.read_text(encoding='utf-8').split('\ntry:\n', 1)
prefix = prefix.replace('build/d1_console_android', 'build/d2_current_android')
ns = {'__file__': str(source), '__name__': '_d2_current_android'}
exec(compile(prefix, str(source), 'exec'), ns)
ui, wait, action = ns['ui'], ns['wait'], ns['action']
PKG, ACTIVITY = ns['PKG'], ns['ACTIVITY']
sys.path.insert(0, str(root))
from ci.phase2d2.report_contract import validate_report

checks = []
failure = None


def program(ops):
    nonce = uuid.uuid4().hex
    payload = base64.b64encode(json.dumps(ops, ensure_ascii=False).encode()).decode()
    ui.adb(
        'shell',
        'am',
        'start',
        '--activity-single-top',
        '-n',
        ACTIVITY,
        '--es',
        'nte_ci_input_connection_program_b64',
        payload,
        '--es',
        'nte_ci_input_connection_nonce',
        nonce,
    )
    state = wait(
        lambda s: s.get('input_connection', {}).get('nonce') == nonce,
        'Actual InputConnection result missing',
    )
    assert 'error_type' not in state['input_connection'], state['input_connection']
    return state


def type_name(text):
    state = wait(lambda s: bool(s['persistence']['name_input']), 'Name field absent')
    ui.tap(state['persistence']['name_input']['rect'], state)
    state = wait(lambda s: s['persistence']['name_input']['focus'], 'Name field focus')
    program(
        [
            ['finishComposingText'],
            ['setSelection', 0, len(state['persistence']['name_input']['text'])],
            ['commitText', text],
        ]
    )
    state = wait(
        lambda s: s['persistence']['name_input']['text'] == text,
        'Visible name differs from real native editor',
    )
    assert state['input_connection']['native_state']['text'] == text
    ui.adb('shell', 'input', 'keyevent', '4')
    return state


def home():
    for _ in range(8):
        state = ui.fresh()
        if (
            not state.get('console')
            and not state.get('debug')
            and not state.get('modal')
        ):
            return state
        ui.adb('shell', 'input', 'keyevent', '4')
        time.sleep(0.35)
    raise AssertionError('Could not return from modal to application')


try:
    bootstrap = rest.split("    assert s['console']['board']", 1)[0]
    exec(
        compile(
            'try:\n' + bootstrap + 'except Exception:\n    raise\n', str(source), 'exec'
        ),
        ns,
    )
    state = ns['s']
    ns['tap'](state['console']['plan_actions'], state, 'Plan actions')
    action('Umbenennen')
    # Exact old counterprobe key sequence, now required to succeed.
    state = wait(lambda s: bool(s['persistence']['name_input']), 'Rename field')
    ui.tap(state['persistence']['name_input']['rect'], state)
    wait(lambda s: s['persistence']['name_input']['focus'], 'Rename focus')
    old = state['persistence']['name_input']['text']
    ui.adb('shell', 'input', 'keyevent', '123')
    for _ in old:
        ui.adb('shell', 'input', 'keyevent', '67')
    ui.adb('shell', 'input', 'text', 'D2_RENAME_PROBE')
    wait(
        lambda s: s['persistence']['name_input']['text'] == 'D2_RENAME_PROBE',
        'Original real-key probe failed after fix',
    )
    ui.adb('shell', 'input', 'keyevent', '4')
    action('Übernehmen')
    state = wait(lambda s: bool(s.get('console')), 'Console return')
    assert state['console']['plan']['name'] == 'D2_RENAME_PROBE'
    checks.append({'case': 'H01_EXACT_OLD_KEYBOARD_PATH', 'result': 'PASS'})
    plan_name = 'D2_PRIVATE_PLAN_ÄÖÜß'
    compare_name = 'D2_PRIVATE_COMPARE_Äß'
    ns['tap'](state['console']['plan_actions'], state, 'Plan actions')
    action('Umbenennen')
    type_name(plan_name)
    action('Übernehmen')
    state = wait(lambda s: bool(s.get('console')), 'Console after Umlaut')
    assert state['console']['plan']['name'] == plan_name
    ns['tap'](state['console']['plan_actions'], state, 'Plan actions')
    action('Umbenennen')
    type_name('D2_CANCELLED_NAME')
    action('Abbrechen')
    state = wait(lambda s: bool(s.get('console')), 'Console after cancel')
    assert state['console']['plan']['name'] == plan_name
    checks.append({'case': 'UNICODE_REPLACE_ACCEPT_CANCEL', 'result': 'PASS'})
    # Real document export and native provider import, existing Plan v1.
    ns['tap'](state['console']['plan_actions'], state, 'Plan actions')
    action('Diesen Plan exportieren')
    action('In Downloads speichern')
    paths = []
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        paths = [
            p.strip()
            for p in ui.adb(
                'shell',
                'find',
                '/sdcard/Download',
                '-maxdepth',
                '1',
                '-name',
                'NTE_Konsolenplaene_*.json',
            ).splitlines()
            if p.strip()
        ]
        if paths:
            break
        time.sleep(0.5)
    assert paths
    raw = subprocess.check_output(['adb', 'exec-out', 'cat', paths[-1]])
    (ui.out / 'EXPORTED_PLAN.json').write_bytes(raw)
    doc = json.loads(raw)
    assert doc['content_type'] == 'NTE_CONSOLE_PLANS' and doc['current_id'] is None
    home()
    ns['settings']()
    action('Inventar')
    action('Konsole planen')
    state = wait(lambda s: bool(s.get('console')), 'Console reopen')
    assert state['console']['plan']['name'] == plan_name
    ns['tap'](state['console']['plan_actions'], state, 'Plan actions')
    action('Pläne importieren')
    assert ns['ns']['document'](Path(paths[-1]).name), (
        'Native provider could not select exported plan'
    )
    state = wait(
        lambda s: (
            s.get('modal', {}).get('title') == 'Konsole – Importergebnis'
            and s['modal'].get('entry_count') == 1
            and bool(s['modal'].get('rows'))
        ),
        'Import result list and row',
    )
    outcome = state['modal']['rows'][0]['name']
    assert 'übersprungen' in outcome and 'Gleicher Inhalt' in outcome, outcome
    ns['capture']('native_import_result_list')
    ui.tap(state['modal']['cancel'], state)
    state = wait(lambda s: bool(s.get('console')), 'Console after result close')
    assert state['console']['plan']['name'] == plan_name
    checks.append({'case': 'NATIVE_PROVIDER_EXPORT_IMPORT_NOOP', 'result': 'PASS'})
    home()
    ns['settings']()
    action('Vergleich speichern unter')
    type_name(compare_name)
    action('Speichern')
    home()
    # Both actual app reports, no re-created or filtered report substitutes.
    for mode in ['SHORT', 'FULL']:
        state = home()
        ui.tap(state['debug_button'], state)
        if mode == 'FULL':
            action('Bericht: Kurzbericht (Standard)')
            action('Vollständig')
        action('In Downloads speichern')
        action('Fortfahren')
        time.sleep(2)
        paths = [
            p.strip()
            for p in ui.adb(
                'shell',
                'find',
                '/sdcard/Download',
                '-maxdepth',
                '1',
                '-name',
                'NTE_Debugbericht_*.txt',
            ).splitlines()
            if p.strip()
        ]
        assert paths
        path = max(paths)
        raw = subprocess.check_output(['adb', 'exec-out', 'cat', path])
        # Preserve the actual file even if schema/privacy verification fails.
        (ui.out / ('APP_REPORT_' + mode + '.txt')).write_bytes(raw)
        validate_report(
            raw,
            mode,
            [plan_name, compare_name, 'D2_CANCELLED_NAME', 'D2_RENAME_PROBE'],
        )
        checks.append({'case': 'PRIVATE_NAMES_ABSENT_' + mode, 'result': 'PASS'})
    home()
    ui.adb('shell', 'am', 'force-stop', PKG)
    ns['launch']()
    ns['capture']('after_process_restart')
    ns['settings']()
    action('Inventar')
    # Cold restart loads the 2,000-piece inventory asynchronously. Wait for
    # the real menu; never tap again or substitute a successful model state.
    state = wait(
        lambda s: (
            s.get('inventory', {}).get('loaded') is True
            and s['inventory'].get('loading') is False
            and 'Konsole planen' in s.get('debug', {}).get('buttons', {})
        ),
        'Inventory menu did not become visible after process restart',
        90,
    )
    ns['capture']('restart_inventory_menu_ready')
    action('Konsole planen')
    state = wait(lambda s: bool(s.get('console')), 'Console restart')
    assert state['console']['plan']['name'] == plan_name
    checks.append({'case': 'RENAME_SURVIVES_PROCESS_RESTART', 'result': 'PASS'})
    ns['capture']('after_native_tests')
except Exception:
    failure = traceback.format_exc()
finally:
    # Preserve the last real screen/state even when a test assertion fails.
    diagnostic_errors = []
    try:
        ns['capture']('final_observed_state')
    except Exception:
        diagnostic_errors.append(traceback.format_exc())
    (ui.out / 'D2_ANDROID_RESULT.json').write_text(
        json.dumps(
            {
                'status': 'FAIL' if failure else 'PASS',
                'checks': checks,
                'failure': failure,
                'diagnostic_errors': diagnostic_errors,
            },
            indent=2,
        )
        + '\n',
        encoding='utf-8',
        newline='\n',
    )
assert not failure, failure
