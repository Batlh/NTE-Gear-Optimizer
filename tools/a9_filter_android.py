"""CI-only actual taps: approved Ark filter and device-test target geometry."""

import json, os, subprocess, time, traceback

os.environ['NTE_A3_OUTPUT_DIR'] = 'build/a9_filter_android'
import a3_android_common as ui
from ci_catalog_expectations import EXPECTED_ARK_IDS, assert_complete_ark_choices

records = []
failure = None
targets = []


def target(name, rect, state):
    x, y, w, h = ui.screen_rect(rect, state)
    targets.append(
        {
            'name': name,
            'point': [round(x + w / 2), round(y + h / 2)],
            'rect': [x, y, w, h],
            'screen': state['native_surface']['screen_rect'],
            'frame': state['frame'],
            'scope': 'Actual emulator window geometry; device inset/density must match.',
        }
    )


def open_arks():
    rect, s = ui.reach(
        lambda s: s['selectors']['Ark']['rect'], lambda s: s['page_scroll']
    )
    target('Ark-Auswahl', rect, s)
    ui.tap(rect, s)
    s = ui.fresh()
    return s


try:
    ui.adb('shell', 'am', 'force-stop', 'io.github.batlh.nte_gear_optimizer')
    from c1_fixture_state import preserve_fixture_state

    preserve_fixture_state(ui, 'a9_filter_android')
    ui.adb('shell', 'wm', 'size', '1080x2316')
    ui.adb('shell', 'wm', 'density', '420')
    ui.adb(
        'shell',
        'am',
        'start',
        '-n',
        'io.github.batlh.nte_gear_optimizer/org.kivy.android.PythonActivity',
        '--ez',
        'nte_ci_test',
        'true',
        '--ez',
        'nte_a3_cause',
        'true',
    )
    for _ in range(40):
        time.sleep(1)
        try:
            s = ui.state()
            break
        except AssertionError:
            pass
    else:
        raise AssertionError('No app state')
    rect, s = ui.reach(
        lambda s: s['selectors']['Charakter']['rect'], lambda s: s['page_scroll']
    )
    target('Charakterauswahl', rect, s)
    ui.tap(rect, s)
    s = ui.fresh()
    row = next(r for r in s['modal']['rows'] if r['id'] == 'ADLER')
    assert row['rect'] is not None
    target('Adler', row['rect'], s)
    ui.tap(s['modal']['cancel'], s)
    ui.choose('Charakter', 'ADLER')
    s = open_arks()
    rows = [r for r in s['modal']['rows'] if r['id'] is not None]
    assert len(rows) == 11 and all(
        'Condensate' in r['name'] and 'Synthesis' not in r['name'] for r in rows
    )
    records.append(
        {
            'case': 'ADLER_ELEVEN_CONDENSATE',
            'count': len(rows),
            'rows': [{'id': r['id'], 'name': r['name']} for r in rows],
        }
    )
    ui.tap(s['modal']['cancel'], s)
    rect, s = ui.reach(
        lambda s: s['ark_filter']['toggle_rect'], lambda s: s['page_scroll']
    )
    target('Alle Arks anzeigen', rect, s)
    ui.tap(rect, s)
    s = open_arks()
    assert_complete_ark_choices(s['modal']['rows'])
    records.append({'case': 'SHOW_ALL_OVERRIDE', 'count': len(EXPECTED_ARK_IDS)})
    ui.tap(s['modal']['cancel'], s)
    rect, s = ui.reach(
        lambda s: s['ark_filter']['toggle_rect'], lambda s: s['page_scroll']
    )
    ui.tap(rect, s)
    s = ui.fresh()
    assert not s['ark_filter']['show_all']
    # Actual no-choice selection, no programmatic VM write.
    ui.choose('Charakter', None)
    s = open_arks()
    assert_complete_ark_choices(s['modal']['rows'])
    records.append({'case': 'NO_CHARACTER_UNFILTERED', 'count': len(EXPECTED_ARK_IDS)})
    ui.tap(s['modal']['cancel'], s)
    for _ in range(3):
        s = ui.fresh()
        target('Weiter zu Schritt ' + str(s['step'] + 2), s['next'], s)
        ui.tap(s['next'], s)
    s = ui.fresh()
    target('Debug', s['debug_button'], s)
    ui.tap(s['debug_button'], s)
    s = ui.fresh()
    for label, rect in s['debug']['buttons'].items():
        if 'exportieren' in label or 'Grafik-Diagnose' in label:
            if ui.visible(rect, s['debug_scroll'], s):
                target(label, rect, s)
    rect, s = ui.reach(
        lambda s: next(
            r
            for label, r in s['debug']['buttons'].items()
            if 'Grafik-Diagnose' in label
        ),
        lambda s: s['debug_scroll'],
    )
    target('Grafik-Diagnose', rect, s)
    ui.tap(rect, s)
    s = ui.fresh()
    rect, s = ui.reach(
        lambda s: next(
            r for label, r in s['debug']['buttons'].items() if 'Ruhe messen' in label
        ),
        lambda s: s['debug_scroll'],
    )
    target('5 Sekunden Ruhe messen', rect, s)
    (ui.out / 'final.png').write_bytes(
        subprocess.check_output(['adb', 'exec-out', 'screencap', '-p'])
    )
except Exception:
    failure = traceback.format_exc()
    try:
        (ui.out / 'failure_state.json').write_text(
            json.dumps(ui.state(), ensure_ascii=False, indent=2),
            encoding='utf-8',
            newline='\n',
        )
    except Exception:
        pass
finally:
    (ui.out / 'result.json').write_text(
        json.dumps(
            {
                'status': 'PASS' if failure is None else 'FAIL',
                'failure': failure,
                'records': records,
                'targets': targets,
            },
            ensure_ascii=False,
            indent=2,
        )
        + '\n',
        encoding='utf-8',
        newline='\n',
    )
assert failure is None, failure
