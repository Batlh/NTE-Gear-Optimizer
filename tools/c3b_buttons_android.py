"""CI emulator only, exact requested geometry and OS font settings."""

import os, sys, json, subprocess, traceback
from pathlib import Path

assert os.environ.get('GITHUB_ACTIONS') == 'true'
scale = float(os.environ['NTE_C3B_FONT_SCALE'])
assert scale in (1.0, 1.3)
source = Path(__file__).with_name('c1_storage_android.py')
prefix = (
    source.read_text(encoding='utf-8')
    .split('\ntry:\n')[0]
    .replace('build/c1_storage_android', 'build/c3b_buttons_android_' + str(scale))
)
ns = {'__file__': str(source), '__name__': '_c3b_button_helpers'}
exec(compile(prefix, str(source), 'exec'), ns)
ui, wait, launch = ns['ui'], ns['wait'], ns['launch']
failure = None
layouts = {}
targets = []
try:
    assert ui.adb('get-serialno').strip().startswith('emulator-')
    subprocess.run([sys.executable, 'tools/a10_install_emulator.py'], check=True)
    ui.adb('shell', 'wm', 'size', '1080x2210')
    ui.adb('shell', 'wm', 'density', '420')
    ui.adb('shell', 'settings', 'put', 'system', 'font_scale', str(scale))
    launch()
    ui.choose('Charakter', 'ADLER')
    ui.choose('Leistungstyp', 'DAMAGE')
    ui.choose('Skalierung', 'ANG')
    for step in (1, 2):
        s = ui.fresh()
        ui.tap(s['next'], s)
        wait(lambda s: s['step'] == step, 'Guided step missing')
    s = ui.fresh()
    m = s['inventory']['metrics']
    assert abs(m['density'] - 2.625) < 0.001 and abs(m['fontscale'] - scale) < 0.01, m
    for slot in ('x', 'y'):
        rect, s = ui.reach(
            lambda s: s['inventory']['take_buttons'][slot], lambda s: s['page_scroll']
        )
        row = s['inventory']['take_button_layout'][slot]
        assert (
            row['texture'][0] <= row['size'][0] and row['texture'][1] <= row['size'][1]
        ), row
        layouts[slot] = row
        ui.record('buttons_' + slot + '_font_' + str(scale))
        x, y, w, h = ui.screen_rect(rect, s)
        targets.append(
            {
                'slot': slot,
                'x': x + w / 2,
                'y': y + h / 2,
                'screen': [1080, 2210],
                'density': 2.625,
                'fontscale': scale,
                'scope': 'MEASURED_AVD_NOT_SAMSUNG',
            }
        )
        ui.tap(rect, s)
        wait(
            lambda s: s.get('debug') is not None or s.get('modal') is not None,
            'Inventory target missing',
        )
        ui.adb('shell', 'input', 'keyevent', '4')
        wait(
            lambda s: s.get('debug') is None and s.get('modal') is None,
            'Close inventory target',
        )
except Exception:
    failure = traceback.format_exc()
finally:
    (ui.out / 'button_layout.json').write_text(
        json.dumps(
            {
                'status': 'FAIL' if failure else 'PASS',
                'failure': failure,
                'take_buttons': layouts,
                'targets': targets,
                'scope': 'AVD geometry only, not Samsung',
            },
            ensure_ascii=False,
            indent=2,
        )
        + '\n',
        encoding='utf-8',
        newline='\n',
    )
assert failure is None, failure
