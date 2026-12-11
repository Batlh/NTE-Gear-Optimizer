"""Actual Back/window-flag checks and measured reference targets on isolated AVD."""

from pathlib import Path
import json
import os
import re
import subprocess
import time
import traceback
import xml.etree.ElementTree as ET

assert os.environ.get('GITHUB_ACTIONS') == 'true'
source = Path(__file__).with_name('a7_variants_android.py')
prefix = source.read_text(encoding='utf-8').split('\ntry:\n    from a7_prepare_locale')[
    0
]
prefix = prefix.replace('build/a7_variants_android', 'build/a10_controls_android')
namespace = {'__file__': str(source), '__name__': '_a10_shared_android_helpers'}
exec(compile(prefix, str(source), 'exec'), namespace)
ui, PKG, ACTIVITY, page, idle, action, shot = (
    namespace[k] for k in ['ui', 'PKG', 'ACTIVITY', 'page', 'idle', 'action', 'shot']
)
targets, checks = [], []
failure = None
raw_tap = ui.tap
context = 'START'


def tap(rect, s):
    x, y, w, h = ui.screen_rect(rect, s)
    label = context
    for name, row in s.get('selectors', {}).items():
        if row.get('rect') == rect:
            label += ': ' + name
    for name, bounds in (s.get('debug') or {}).get('buttons', {}).items():
        if bounds == rect:
            label += ': ' + name
    modal = s.get('modal') or {}
    for row in modal.get('rows', []):
        if row.get('rect') == rect:
            label += ': ' + str(row.get('name', row.get('id')))
    if modal.get('cancel') == rect:
        label += ': Abbrechen'
    if s.get('next') == rect:
        label += ': Weiter'
    if s.get('debug_button') == rect:
        label += ': Debug'
    targets.append(
        {
            'sequence': len(targets) + 1,
            'state': context,
            'step': s['step'] + 1,
            'action': label,
            'x': round(x + w / 2),
            'y': round(y + h / 2),
            'width': 1080,
            'height': 2316,
            'basis': 'MEASURED_AVD_420DPI_NOT_SAMSUNG_GUARANTEE',
        }
    )
    raw_tap(rect, s)


ui.tap = tap


def action(prefix):
    s = ui.fresh()
    labels = [x for x in s['debug']['buttons'] if x.startswith(prefix)]
    assert len(labels) == 1, (prefix, labels)
    # Export confirmation is intentionally not a scroll list. Its actual
    # measured ModalView bounds are the visibility boundary in that state.
    rect, s = ui.reach(
        lambda s: s['debug']['buttons'][labels[0]],
        lambda s: s['debug_scroll'] or s['debug']['bounds'],
    )
    tap(rect, s)
    return idle()


def menu():
    s = idle()
    tap(s['debug_button'], s)
    return idle()


def key_back(expected_step, name):
    before = idle()['comparison_inputs']
    ui.adb('shell', 'input', 'keyevent', '4')
    after = idle()
    assert after['step'] == expected_step, (name, after['step'])
    assert after['comparison_inputs'] == before, name
    checks.append({'name': name, 'status': 'PASS', 'step': expected_step + 1})
    return after


def screen_flag(name, expected):
    # One action, bounded read-only observation of its asynchronous native
    # effect. Never repeat the click/Home or change the expected flag.
    started = time.monotonic()
    history = []
    while True:
        raw = ui.adb('shell', 'dumpsys', 'window', 'windows')
        sections = re.split(r'(?=\n\s*Window #)', raw)
        app_windows = [
            s
            for s in sections
            if len(s.split('\n', 2)) > 1
            if PKG in s.split('\n', 2)[1]
        ]
        app_windows = [s for s in app_windows if 'mAttrs=' in s or 'mAttrs =' in s]
        assert app_windows, 'No actual app Window mAttrs evidence'
        flags = []
        for block in app_windows:
            match = re.search(r'\bfl=([^\n}]*)', block)
            assert match, 'Unknown Window dump flag format'
            value = match.group(1).strip()
            flags.append(
                bool(int(value, 16) & 128)
                if re.fullmatch(r'(?:0x)?[0-9a-fA-F]+', value)
                else 'KEEP_SCREEN_ON' in value
            )
        history.append(
            {
                'elapsed_ms': round((time.monotonic() - started) * 1000, 3),
                'flags': flags,
            }
        )
        if any(flags) is expected or time.monotonic() - started >= 10:
            (ui.out / (name + '_windows.txt')).write_text(
                raw, encoding='utf-8', newline='\n'
            )
            (ui.out / (name + '_flag_poll_history.json')).write_text(
                json.dumps(history, indent=2), encoding='utf-8', newline='\n'
            )
            assert any(flags) is expected, (name, flags, history)
            checks.append(
                {
                    'name': name,
                    'status': 'PASS',
                    'native_keep_screen_on': expected,
                    'read_only_wait_ms': history[-1]['elapsed_ms'],
                }
            )
            return
        time.sleep(0.1)


try:
    from a7_prepare_locale import prepare_locale

    locale_setup = prepare_locale()
    ui.adb('shell', 'wm', 'size', '1080x2316')
    ui.adb('shell', 'wm', 'density', '420')
    ui.adb('shell', 'am', 'force-stop', PKG)
    from c1_fixture_state import preserve_fixture_state

    preserve_fixture_state(ui, 'a10_controls_android')
    ui.adb('logcat', '-c')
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
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        time.sleep(1)
        try:
            s = ui.state()
            break
        except AssertionError:
            continue
    else:
        raise AssertionError('App did not start')
    pid = ui.adb('shell', 'pidof', PKG).strip()
    assert not idle()['screen_awake']['requested']
    screen_flag('default_off', False)
    context = 'SELECT_CHARACTER_ADLER'
    ui.choose('Charakter', 'ADLER')
    s = idle()
    rect, s = ui.reach(
        lambda s: s['ark_filter']['toggle_rect'], lambda s: s['page_scroll']
    )
    context = 'ALL_ARKS_ON'
    tap(rect, s)
    s = idle()
    assert s['ark_filter']['show_all']
    context = 'OPEN_ARK_CANCEL'
    rect, s = ui.reach(
        lambda s: s['selectors']['Ark']['rect'], lambda s: s['page_scroll']
    )
    tap(rect, s)
    s = idle()
    tap(s['modal']['cancel'], s)
    assert not idle().get('modal')
    context = 'SELECT_PROFILE_DAMAGE'
    ui.choose('Leistungstyp', 'DAMAGE')
    context = 'SELECT_SCALE_ANG'
    ui.choose('Skalierung', 'ANG')
    context = 'NEXT_STEP2'
    page(1)
    context = 'FIRST_NUMERIC_FIELD'
    rect, s = ui.reach(
        lambda s: s['inputs']['current:ScaleDirect']['rect'], lambda s: s['page_scroll']
    )
    tap(rect, s)
    # One real input after focus and the actual native editor are ready. No
    # injection into app state and no repeated typing to conceal a lost input.
    namespace['wait_editor']('current:ScaleDirect')
    ui.adb('shell', 'input', 'text', '2560')
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        s = idle()
        if s['inputs']['current:ScaleDirect']['text'] == '2560':
            break
    else:
        raise AssertionError(
            'PRECONDITION_INPUT_NOT_DELIVERED: one native 2560 input is not visible before Back'
        )
    (ui.out / 'before_keyboard_back_state.json').write_text(
        json.dumps(s, ensure_ascii=False, indent=2), encoding='utf-8', newline='\n'
    )
    assert ui.read_ime_state(ui.adb('shell', 'dumpsys', 'input_method'))['shown']
    # Read the actual system-navigation arrow, never invent a coordinate.
    ui.adb('shell', 'uiautomator', 'dump', '--windows', '/sdcard/a10_ime.xml')
    raw_xml = ui.adb('shell', 'cat', '/sdcard/a10_ime.xml')
    (ui.out / 'keyboard_all_windows.xml').write_text(
        raw_xml, encoding='utf-8', newline='\n'
    )
    shot('keyboard_before_close')
    xml = ET.fromstring(raw_xml)
    arrows = [
        n
        for n in xml.iter('node')
        if n.get('resource-id') == 'com.android.systemui:id/back'
    ]
    if len(arrows) == 1:
        x1, y1, x2, y2 = map(int, re.findall(r'\d+', arrows[0].get('bounds', '')))
        targets.append(
            {
                'sequence': len(targets) + 1,
                'state': 'KEYBOARD_OPEN',
                'step': 2,
                'action': 'Tastatur-Pfeil',
                'x': (x1 + x2) // 2,
                'y': (y1 + y2) // 2,
                'width': 1080,
                'height': 2316,
                'basis': 'MEASURED_SYSTEM_UI',
            }
        )
        ui.adb('shell', 'input', 'tap', str((x1 + x2) // 2), str((y1 + y2) // 2))
    else:
        checks.append(
            {
                'name': 'AVD_ARROW_ACCESSIBILITY',
                'status': 'UNVERIFIED',
                'xml_root': xml.tag,
                'matches': len(arrows),
                'scope': 'No invented tap coordinate; Samsung reference measured separately from supplied F11 screenshot.',
            }
        )
        ui.adb('shell', 'input', 'keyevent', '4')
    s = idle()
    assert s['step'] == 1 and s['inputs']['current:ScaleDirect']['text'] == '2560'
    assert not ui.read_ime_state(ui.adb('shell', 'dumpsys', 'input_method'))['shown']
    checks.append({'name': 'BACK_KEYBOARD_ONLY', 'status': 'PASS'})
    context = 'NEXT_STEP3'
    page(2)
    context = 'NEXT_STEP4'
    page(3)
    for step in (2, 1, 0):
        key_back(step, 'BACK_TO_STEP_' + str(step + 1))
    context = 'SELECTOR_BACK_CANCEL'
    rect, s = ui.reach(
        lambda s: s['selectors']['Ark']['rect'], lambda s: s['page_scroll']
    )
    tap(rect, s)
    before = idle()['ark_id']
    s = key_back(0, 'BACK_SELECTOR_CANCEL')
    assert not s.get('modal') and s['ark_id'] == before
    context = 'DEBUG_SCREEN_AWAKE_ON'
    menu()
    s = action('Bildschirm anlassen')
    assert s['screen_awake']['requested'] and s['screen_awake']['applied']
    screen_flag('enabled', True)
    action('Schließen')
    context = 'DEBUG_SCREEN_AWAKE_OFF'
    menu()
    action('Bildschirm anlassen')
    screen_flag('disabled', False)
    action('Schließen')
    menu()
    action('Bildschirm anlassen')
    action('Schließen')
    ui.adb('shell', 'input', 'keyevent', '3')
    time.sleep(1)
    screen_flag('background_cleared', False)
    ui.adb('shell', 'am', 'start', '--activity-single-top', '-n', ACTIVITY)
    s = idle()
    assert ui.adb('shell', 'pidof', PKG).strip() == pid
    assert s['screen_awake']['requested'] and s['screen_awake']['applied']
    screen_flag('resume_restores_on', True)
    assert s['screen_awake']['label'] == 'AN'
    menu()
    action('Bildschirm anlassen')
    screen_flag('explicit_off_after_resume', False)
    action('Schließen')
    context = 'DEBUG_DIALOG_BACK'
    menu()
    s = key_back(0, 'BACK_DEBUG_CANCEL')
    assert not s.get('debug')
    context = 'EXPORT_CONFIRM_BACK'
    menu()
    action('In Downloads speichern')
    s = key_back(0, 'BACK_CONFIRM_CANCEL')
    assert s.get('debug') and 'In Downloads speichern' in s['debug']['buttons']
    s = key_back(0, 'BACK_ROOT_MENU_AFTER_CANCEL')
    assert not s.get('debug')
    context = 'SHARE_EXPORT_CONFIRM_CANCEL'
    menu()
    action('Debug-Bericht exportieren')
    action('Abbrechen')
    action('Schließen')
    context = 'GRAPHICS_IDLE'
    menu()
    action('Grafik-Diagnose')
    context = 'GRAPHICS_CARD_TEXTURE_OBSERVATION_TOGGLE'
    action('Karten-/Texturbeobachtung')
    action('Karten-/Texturbeobachtung')
    action('5 Sekunden Ruhe messen')
    time.sleep(7)
    context = 'FULL_REPORT_SELECT'
    menu()
    action('Bericht:')
    action('Vollständig')
    context = 'EXPORT_DOWNLOADS'
    action('In Downloads speichern')
    action('Fortfahren')
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        s = idle()
        if s.get('debug') and 'Schließen' in s['debug']['buttons']:
            break
    else:
        raise AssertionError('No export-complete dialog')
    shot('export_complete')
    action('Schließen')
    ui.collect_private_debug()
    # 2C-1: first root Back is a notice; a second within 2 s exits.
    ui.adb('shell', 'input', 'keyevent', '4')
    time.sleep(0.25)
    assert ui.adb('shell', 'pidof', PKG).strip(), 'First root Back exited'
    ui.adb('shell', 'input', 'keyevent', '4')
    time.sleep(1)
    from a10_activity_evidence import home_focus_evidence

    resolved = ui.adb(
        'shell',
        'cmd',
        'package',
        'resolve-activity',
        '--brief',
        '-a',
        'android.intent.action.MAIN',
        '-c',
        'android.intent.category.HOME',
    )
    deadline = time.monotonic() + 10
    while True:
        activities = ui.adb('shell', 'dumpsys', 'activity', 'activities')
        windows = ui.adb('shell', 'dumpsys', 'window')
        evidence = home_focus_evidence(resolved, windows, activities, PKG)
        if evidence['status'] == 'PASS' or time.monotonic() >= deadline:
            break
        time.sleep(0.1)
    for name, value in [
        ('activities', activities),
        ('windows', windows),
        ('resolved_home', resolved),
    ]:
        (ui.out / ('root_back_' + name + '.txt')).write_text(
            value, encoding='utf-8', newline='\n'
        )
    (ui.out / 'root_back_evidence.json').write_text(
        json.dumps(evidence, ensure_ascii=False, indent=2),
        encoding='utf-8',
        newline='\n',
    )
    assert evidence['status'] == 'PASS', evidence
    checks.append(
        {
            'name': 'BACK_FIRST_STEP_DOUBLE_PRESS_EXIT',
            'status': 'PASS',
            'evidence': evidence,
        }
    )
except Exception:
    failure = traceback.format_exc()
finally:
    # Diagnostic collection never replaces the primary assertion/traceback.
    diagnostic_errors = []
    try:
        last = ui.state()
        (ui.out / 'controls_last_state.json').write_text(
            json.dumps(last, ensure_ascii=False, indent=2),
            encoding='utf-8',
            newline='\n',
        )
        ui.collect_private_debug()
    except Exception:
        diagnostic_errors.append(traceback.format_exc())
    shot('controls_last_observed_screen')
    log = subprocess.run(
        ['adb', 'logcat', '-d'],
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace',
    )
    (ui.out / 'unfiltered_logcat.txt').write_text(
        log.stdout + log.stderr, encoding='utf-8', newline='\n'
    )
    result = {
        'status': 'FAIL' if failure else 'PASS',
        'failure': failure,
        'checks': checks,
        'diagnostic_errors': diagnostic_errors,
        'targets': targets,
        'source_commit': os.environ['GITHUB_SHA'],
        'scope': 'Isolated AVD real input; coordinates measured at1080x2316/420dpi, must cross-check Samsung screenshots.',
    }
    (ui.out / 'result.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8', newline='\n'
    )
    import csv

    with (ui.out / 'ADB_TARGETS_2A10.tsv').open('x', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                'sequence',
                'state',
                'step',
                'action',
                'x',
                'y',
                'width',
                'height',
                'basis',
            ],
            delimiter='\t',
            lineterminator='\n',
        )
        writer.writeheader()
        writer.writerows(targets)
assert not failure, failure
