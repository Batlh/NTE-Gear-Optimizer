"""CI-only actual input hint and selected-row screenshot after selector regression."""

import json, time
import a3_android_common as ui

if ui.os.environ.get('NTE_VISUAL_DIAGNOSTIC_ONLY') == '1':
    probe = json.loads(ui.Path('build/a3_probe_apk.json').read_text(encoding='utf-8'))
    ui.adb('install', '-r', probe['apk'])
ui.adb('shell', 'am', 'force-stop', 'io.github.batlh.nte_gear_optimizer')
from c1_fixture_state import preserve_fixture_state

preserve_fixture_state(ui, 'a4_android_visual_hint')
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
        if s['step'] == 0 and 'input_hints' in s:
            break
    except AssertionError, KeyError:
        pass
else:
    raise AssertionError('Fresh visual test session unavailable')
from a5_header_geometry import verify_rectangles

# Initial CI snapshot may precede the first BoxLayout pass (title width 0).
# Wait for positive, stable observed rectangles; alignment assertions below
# remain unchanged and a stable misalignment still fails immediately.
layout_observations = [s['header']]
previous_header = None
for _ in range(20):
    current_header = s['header']
    if all(r[2] > 0 and r[3] > 0 for r in current_header.values()):
        if current_header == previous_header:
            break
        previous_header = current_header
    else:
        previous_header = None
    s = ui.fresh()
    layout_observations.append(s['header'])
else:
    raise AssertionError(('Header layout did not settle', layout_observations))
(ui.out / 'header_layout_observations.json').write_text(
    json.dumps(layout_observations, indent=2) + '\n', encoding='utf-8', newline='\n'
)
header_result = verify_rectangles(s['header'])
(ui.out / 'header_geometry.json').write_text(
    json.dumps(header_result, indent=2) + '\n', encoding='utf-8', newline='\n'
)
(ui.out / 'header_centered.png').write_bytes(
    __import__('subprocess').check_output(['adb', 'exec-out', 'screencap', '-p'])
)
assert s['inputs']['level:ArkLevel']['text'] == ''
s, ime = ui.field('level:ArkLevel', '80.8', 'design_ark_level_hint_without_ark')
(ui.out / 'compositor_ime_open.txt').write_text(
    ui.adb('shell', 'dumpsys', 'SurfaceFlinger'), encoding='utf-8', newline='\n'
)
(ui.out / 'state_ime_open.json').write_text(
    json.dumps(s, ensure_ascii=True, indent=2) + '\n', encoding='utf-8', newline='\n'
)
assert s['inputs']['level:ArkLevel']['text'] == '80.8'
assert s['input_hints']['level:ArkLevel'] and s['ark_id'] is None
ui.adb('shell', 'input', 'keyevent', '4')
s = ui.fresh()
assert not ui.read_ime_state(ui.adb('shell', 'dumpsys', 'input_method'))['shown']
s, ime = ui.record('design_after_ime_closed')
(ui.out / 'compositor_ime_closed.txt').write_text(
    ui.adb('shell', 'dumpsys', 'SurfaceFlinger'), encoding='utf-8', newline='\n'
)
(ui.out / 'state_ime_closed.json').write_text(
    json.dumps(s, ensure_ascii=True, indent=2) + '\n', encoding='utf-8', newline='\n'
)
ui.swipe(s['page_scroll'], s)
s = ui.fresh()
ui.record('design_hint_readable_after_scroll')
rect, s = ui.reach(
    lambda s: s['selectors']['Charakter']['rect'], lambda s: s['page_scroll']
)
ui.tap(rect, s)
s = ui.fresh()
assert s.get('modal', {}).get('title') == 'Charakter', s
s, ime = ui.record('design_selector_current')
assert s['modal']['title'] == 'Charakter'
(ui.out / 'compositor_modal.txt').write_text(
    ui.adb('shell', 'dumpsys', 'SurfaceFlinger'), encoding='utf-8', newline='\n'
)
(ui.out / 'state_modal.json').write_text(
    json.dumps(s, ensure_ascii=True, indent=2) + '\n', encoding='utf-8', newline='\n'
)
assert any(
    row['id'] == s['selectors']['Charakter']['selected'] for row in s['modal']['rows']
)
(ui.out / 'visual_result.json').write_text(
    json.dumps(
        {
            'status': 'PASS',
            'actual_ark_level_input': '80.8',
            'hint_without_ark': True,
            'current_selector': 'Charakter',
            'screenshot_review': 'PENDING_BUILDER',
        },
        indent=2,
    )
    + '\n',
    encoding='utf-8',
    newline='\n',
)
print('Actual input hint and current-selection screenshots captured.')
