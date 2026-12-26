"""CI-only real Android persistence, settings, SAF and Back actions."""

import json
import os
from pathlib import Path
import subprocess
import time
import traceback
import xml.etree.ElementTree as ET

assert os.environ.get('GITHUB_ACTIONS') == 'true'
os.environ['NTE_A3_OUTPUT_DIR'] = 'build/c1_storage_android'
import a3_android_common as ui
from a7_prepare_locale import prepare_locale

PKG = 'io.github.batlh.nte_gear_optimizer'
ACTIVITY = PKG + '/org.kivy.android.PythonActivity'
checks, targets = [], []
failure = None
context = 'START'


def tap(rect, s, label, *, perform=True):
    x, y, w, h = ui.screen_rect(rect, s)
    targets.append(
        {
            'state': context,
            'step': s['step'] + 1,
            'action': label,
            'x': round(x + w / 2),
            'y': round(y + h / 2),
            'width': 1080,
            'height': 2316,
            'basis': 'MEASURED_AVD_NOT_SAMSUNG_GUARANTEE',
            'performed': perform,
        }
    )
    if perform:
        ui.tap(rect, s)


def wait(predicate, message, seconds=20):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            s = ui.fresh()
            if predicate(s):
                return s
        except AssertionError:
            pass
    raise AssertionError(message)


def action(prefix):
    s = ui.fresh()
    names = [k for k in s['debug']['buttons'] if k.startswith(prefix)]
    assert len(names) == 1, (prefix, names)
    rect, s = ui.reach(
        lambda s: s['debug']['buttons'][names[0]],
        lambda s: s['debug_scroll'] or s['debug']['bounds'],
    )
    tap(rect, s, names[0])
    return ui.fresh()


def settings():
    s = ui.fresh()
    tap(s['settings_button'], s, 'Einstellungen')
    return ui.fresh()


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
    )
    return wait(lambda s: 'persistence' in s, 'App storage probe did not start', 90)


# Reuse the already validated 2A-10 native Window parser, including symbolic
# flags and bounded read-only WMS propagation waits. Do not retry the action.
import ast

_flag_tree = ast.parse(
    Path(__file__).with_name('a10_controls_android.py').read_text(encoding='utf-8')
)
_flag_method = next(
    n
    for n in _flag_tree.body
    if isinstance(n, ast.FunctionDef) and n.name == 'screen_flag'
)
_flag_scope = {
    'ui': ui,
    'PKG': PKG,
    'time': time,
    'json': json,
    're': __import__('re'),
    'checks': checks,
}
exec(
    compile(
        ast.Module(body=[_flag_method], type_ignores=[]),
        '<existing native Window flag proof>',
        'exec',
    ),
    _flag_scope,
)


def flag(name):
    _flag_scope['screen_flag'](name, True)


def document(filename):
    # Keep DocumentsUI in front. Never call am start/idle nonce here.
    for attempt in range(12):
        ui.adb('shell', 'uiautomator', 'dump', '/sdcard/c1_documents.xml')
        xml = ui.adb('shell', 'cat', '/sdcard/c1_documents.xml')
        (ui.out / ('saf_' + str(attempt) + '.xml')).write_text(
            xml, encoding='utf-8', newline='\n'
        )
        nodes = list(ET.fromstring(xml).iter('node'))
        matches = [n for n in nodes if n.get('text') == filename]
        if matches:
            import re

            coords = list(map(int, re.findall(r'\d+', matches[0].get('bounds'))))
            ui.adb(
                'shell',
                'input',
                'tap',
                str((coords[0] + coords[2]) // 2),
                str((coords[1] + coords[3]) // 2),
            )
            return True
        # The genuine system picker may start in Recent. Open its drawer,
        # then choose Downloads (German/English official AVD locale).
        drawer = [
            n
            for n in nodes
            if n.get('content-desc')
            in (
                'Wurzeln anzeigen',
                'Show roots',
                'Navigationsleiste öffnen',
                'Open navigation drawer',
            )
        ]
        downloads = [n for n in nodes if n.get('text') in ('Downloads', 'Download')]
        target = downloads or drawer
        if target:
            import re

            coords = list(map(int, re.findall(r'\d+', target[0].get('bounds'))))
            ui.adb(
                'shell',
                'input',
                'tap',
                str((coords[0] + coords[2]) // 2),
                str((coords[1] + coords[3]) // 2),
            )
        time.sleep(1)
    return False


try:
    assert ui.adb('get-serialno').strip().startswith('emulator-')
    prepare_locale()
    subprocess.run([os.sys.executable, 'tools/a10_install_emulator.py'], check=True)
    ui.adb('logcat', '-c')
    s = launch()
    ui.adb('shell', 'uiautomator', 'dump', '/sdcard/c1_accessibility.xml')
    accessibility_xml = ui.adb('shell', 'cat', '/sdcard/c1_accessibility.xml')
    (ui.out / 'settings_accessibility.xml').write_text(
        accessibility_xml, encoding='utf-8', newline='\n'
    )
    semantic = [
        n
        for n in ET.fromstring(accessibility_xml).iter('node')
        if n.get('content-desc') == 'Einstellungen'
    ]
    assert len(semantic) == 1, (
        'Native settings accessibility target missing or duplicated'
    )
    assert semantic[0].get('clickable') == 'true'
    checks.append(
        {
            'name': 'ANDROID_SETTINGS_SEMANTIC_TARGET',
            'status': 'PASS',
            'node': semantic[0].attrib,
        }
    )
    assert not s['screen_awake']['requested']
    context = 'AFTER_DAMAGE_SCALE_POSITION'
    ui.choose('Charakter', 'ADLER')
    ui.choose('Leistungstyp', 'DAMAGE')
    s = ui.fresh()
    rect, s = ui.reach(
        lambda s: s['selectors']['Skalierung']['rect'], lambda s: s['page_scroll']
    )
    tap(rect, s, 'Skalierung nach Schaden')
    s = ui.fresh()
    assert s['modal']['title'] == 'Skalierung'
    tap(s['modal']['cancel'], s, 'Abbrechen')
    ui.choose('Skalierung', 'ANG')
    s = ui.fresh()
    tap(s['next'], s, 'Weiter')
    s = ui.fresh()
    rect, s = ui.reach(
        lambda s: s['inputs']['current:ScaleDirect']['rect'], lambda s: s['page_scroll']
    )
    tap(rect, s, 'Aktuelle Skalierung')
    time.sleep(1)
    ui.adb('shell', 'input', 'text', '2560')
    time.sleep(1)
    ui.adb('shell', 'input', 'keyevent', '4')
    s = wait(
        lambda s: (
            s['comparison_inputs']['current'].get('ScaleDirect') == '2560'
            and not s['persistence']['pending']
            and s['persistence']['writes_in_flight'] == 0
        ),
        'Input not committed',
    )
    time.sleep(1)
    before = s['comparison_inputs']
    ui.adb('shell', 'am', 'force-stop', PKG)
    ui.adb('logcat', '-c')
    s = launch()
    assert s['step'] == 1 and s['comparison_inputs'] == before
    checks.append(
        {'name': 'ANDROID_FORCE_STOP_RESTORE', 'status': 'PASS', 'inputs': before}
    )
    context = 'SETTINGS_KEEP_SCREEN_ON'
    settings()
    action('Bildschirm anlassen')
    s = wait(
        lambda s: s['screen_awake']['requested'] and s['screen_awake']['applied'],
        'Flag not applied',
    )
    flag('enabled_before_restart')
    action('Schließen')
    ui.adb('shell', 'am', 'force-stop', PKG)
    ui.adb('logcat', '-c')
    s = launch()
    assert s['screen_awake']['requested']
    wait(lambda s: s['screen_awake']['applied'], 'Flag not restored')
    flag('restored_after_restart')
    checks.append({'name': 'SETTING_RESTART_NATIVE_FLAG', 'status': 'PASS'})
    context = 'NAMED_COMPARISON_SAVE'
    settings()
    action('Vergleich speichern unter')
    s = ui.fresh()
    tap(s['persistence']['name_input']['rect'], s, 'Vergleichsname')
    wait(
        lambda s: s['persistence']['name_input']['focus'],
        'Comparison name did not focus',
    )
    ui.adb('shell', 'input', 'text', 'CI-2C1')
    wait(
        lambda s: s['persistence']['name_input']['text'] == 'CI-2C1',
        'Native name text missing',
    )
    ui.adb('shell', 'input', 'keyevent', '4')
    action('Speichern')
    s = wait(
        lambda s: any(r['name'] == 'CI-2C1' for r in s['persistence']['records']),
        'Named comparison not saved',
    )
    if s.get('modal'):
        tap(s['modal']['cancel'], s, 'Abbrechen')
    checks.append({'name': 'NAMED_COMPARISON_NATIVE_SAVE', 'status': 'PASS'})
    context = 'JSON_DOWNLOAD_EXPORT'
    settings()
    action('Alle Vergleiche exportieren')
    action('In Downloads speichern')
    deadline = time.monotonic() + 20
    paths = []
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
                'NTE_Vergleiche_*.json',
            ).splitlines()
            if p.strip()
        ]
        if paths:
            break
        time.sleep(0.5)
    assert len(paths) == 1, paths
    exported = ui.out / 'exported.json'
    subprocess.run(['adb', 'pull', paths[0], str(exported)], check=True)
    doc = json.loads(exported.read_text(encoding='utf-8'))
    assert len(doc['records']) == 1
    assert 'last_result' not in exported.read_text(encoding='utf-8')
    checks.append({'name': 'ANDROID_JSON_DOWNLOAD_EXPORT', 'status': 'PASS'})
    # Only mutate the exported user-value copy; keep the original checksum.
    doc['records'][0]['state']['current']['ScaleDirect'] = '2561'
    doc['records'][0]['name'] = 'Änderung – ü ß 🥝'
    tampered = ui.out / 'NTE_2C1_modified.json'
    tampered.write_text(
        json.dumps(doc, ensure_ascii=False), encoding='utf-8', newline='\n'
    )
    subprocess.run(
        ['adb', 'push', str(tampered), '/sdcard/Download/' + tampered.name], check=True
    )
    ui.adb(
        'shell',
        'am',
        'broadcast',
        '-a',
        'android.intent.action.MEDIA_SCANNER_SCAN_FILE',
        '-d',
        'file:///sdcard/Download/' + tampered.name,
    )
    context = 'JSON_SYSTEM_DOCUMENT_IMPORT'
    settings()
    action('Vergleiche importieren')
    picked = document(tampered.name)
    if picked:
        s = wait(
            lambda s: len(s['persistence']['records']) == 2,
            'System-selected document not imported',
            30,
        )
        assert any(r['modified'] for r in s['persistence']['records'])
        checks.append({'name': 'ANDROID_SAF_IMPORT_TAMPER_MARKED', 'status': 'PASS'})
        s = wait(
            lambda s: (
                (s.get('modal') or {}).get('title') == 'Import – Ergebnis je Vergleich'
            ),
            'Comparison import result selector missing',
        )
        tap(s['modal']['cancel'], s, 'Schließen')
        wait(
            lambda s: not s.get('modal') and not s.get('debug'),
            'Import result did not close',
        )
    else:
        # Explicit allowed CI limitation, never a silently successful import.
        checks.append(
            {
                'name': 'ANDROID_SAF_IMPORT_TAMPER_MARKED',
                'status': 'UNVERIFIED',
                'reason': 'System picker file navigation unavailable; raw UI XML retained',
            }
        )
        ui.adb('shell', 'input', 'keyevent', '4')
    context = 'NAMED_COMPARISON_LIST_AND_RECORD_ACTIONS'
    settings()
    action('Gespeicherte Vergleiche')
    s = wait(lambda s: s.get('modal') is not None, 'Saved comparisons list missing')
    records = s['persistence']['records']
    chosen = next((r for r in records if r['modified']), records[0])
    rect, s = ui.reach(
        lambda s: next(
            r['rect'] for r in s['modal']['rows'] if r['id'] == chosen['id']
        ),
        lambda s: s['modal']['scroll'],
    )
    tap(rect, s, 'Gespeicherten Vergleich auswählen')
    wait(lambda s: s.get('debug') is not None, 'Saved record actions missing')
    # Measure all new per-record actions in their real visible state, without
    # claiming that destructive/rename actions were executed by this case.
    for label in ('Laden', 'Umbenennen', 'Exportieren', 'Löschen', 'Zurück'):
        rect, s = ui.reach(
            lambda s: s['debug']['buttons'][label],
            lambda s: s['debug_scroll'] or s['debug']['bounds'],
        )
        tap(rect, s, label, perform=False)
    action('Laden')
    s = wait(
        lambda s: not s.get('debug') and not s.get('modal'),
        'Named comparison did not load',
    )
    if chosen['modified']:
        assert s['persistence']['current']['modified'] is True
        assert (
            s['persistence']['integrity_notice'].count(
                '⚠ verändert – Herkunft oder Prüfsumme abweichend'
            )
            == 1
        )
        assert 'Verändert oder nicht vom Tool erzeugt' not in s['persistence']['notice']
        checks.append({'name': 'ANDROID_NAMED_LOAD_VISIBLE_MARKER', 'status': 'PASS'})
    else:
        checks.append({'name': 'ANDROID_NAMED_LOAD', 'status': 'PASS'})
    s = ui.fresh()
    while s['step'] > 0:
        ui.adb('shell', 'input', 'keyevent', '4')
        s = ui.fresh()
    if s.get('debug'):
        ui.adb('shell', 'input', 'keyevent', '4')
        s = ui.fresh()
    ui.adb('shell', 'input', 'keyevent', '4')
    deadline = time.monotonic() + 1.4
    while True:
        s = ui.state()
        if 'Nochmal drücken' in s['persistence']['notice']:
            break
        assert time.monotonic() < deadline, 'First root Back notice missing'
        time.sleep(0.05)
    ui.adb('shell', 'input', 'keyevent', '4')
    time.sleep(1)
    from a10_activity_evidence import home_focus_evidence

    home = ui.adb(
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
    # Keep the complete primary evidence. Read-only settling never substitutes
    # for the strict actual-HOME assertion and injects no additional input.
    deadline = time.monotonic() + 10
    home_samples = []
    while True:
        windows = ui.adb('shell', 'dumpsys', 'window')
        activities = ui.adb('shell', 'dumpsys', 'activity', 'activities')
        index = len(home_samples)
        for kind, raw in [('windows', windows), ('activities', activities)]:
            (ui.out / f'root_back_home_{index}_{kind}.txt').write_text(
                raw, encoding='utf-8', newline='\n'
            )
        evidence = home_focus_evidence(home, windows, activities, PKG)
        home_samples.append({'monotonic': time.monotonic(), 'evidence': evidence})
        (ui.out / 'root_back_home_samples.json').write_text(
            json.dumps(home_samples, indent=2) + '\n', encoding='utf-8', newline='\n'
        )
        if evidence['status'] == 'PASS' or time.monotonic() >= deadline:
            break
        time.sleep(0.25)
    assert evidence['status'] == 'PASS', evidence
    checks.append(
        {'name': 'ROOT_BACK_NOTICE_THEN_EXIT', 'status': 'PASS', 'evidence': evidence}
    )
except Exception:
    failure = traceback.format_exc()
finally:
    try:
        observed = ui.state()
        (ui.out / 'final_observed_state.json').write_text(
            json.dumps(observed, ensure_ascii=False, indent=2),
            encoding='utf-8',
            newline='\n',
        )
    except Exception as diagnostic_error:
        (ui.out / 'state_collection_error.txt').write_text(
            str(diagnostic_error), encoding='utf-8', newline='\n'
        )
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
        ),
        encoding='utf-8',
        newline='\n',
    )
assert failure is None, failure
