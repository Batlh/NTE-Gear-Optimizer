"""CI-only native counterprobe of the unchanged 2D-1b console layout."""

import json
import os
from pathlib import Path
import subprocess
import sys

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
BASE = '5f5cf8e2c5ff10c865fa8215163c53ed72f06811'
root = Path.cwd()
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip() == BASE
driver_head = os.environ['GITHUB_SHA']
if len(sys.argv) == 1:
    codes = []
    for size in ['900x700', '700x900']:
        for font in ['1', '1.3']:
            codes.append(
                subprocess.run(
                    [sys.executable, __file__, size, font], check=False
                ).returncode
            )
    assert codes == [0] * 4, ('Old layout was not specifically reproduced', codes)
    raise SystemExit(0)
size, font = sys.argv[1:]
os.environ.update(
    KIVY_METRICS_DENSITY='1', KIVY_METRICS_FONTSCALE=font, GITHUB_SHA=BASE
)
source = root / 'tools/d1_console_windows.py'
sys.path.insert(0, str(root / 'tools'))
sys.argv = [str(source), size, font]
prefix = source.read_text(encoding='utf-8').split('\napp = ConsoleProbe()')[0]
prefix = prefix.replace('build/d1_console_windows', 'build/d1c_baseline_windows')
ns = {'__file__': str(source), '__name__': '_unchanged_d1b_windows'}
exec(compile(prefix, str(source), 'exec'), ns)
Base, Window, out = ns['ConsoleProbe'], ns['Window'], ns['out']


class OldLayoutProbe(Base):
    def scenarios(self):
        yield 0.5
        self.click(self.settings_button)
        yield 0.2
        yield from self.action('Inventar')
        yield from self.wait(
            lambda: self.inventory_menu.store is not None, 'Inventory load', 60
        )
        yield from self.action('Konsole planen')
        c = self.inventory_menu.console
        yield from self.wait(
            lambda: c.popup is not None and c.selector is not None, 'Console opened'
        )
        yield 0.4
        controls = {}
        for name, widget in [
            ('plan', c.plan_button),
            ('character', c.config_button),
            ('board', c.board),
            ('list', c.selector),
            ('footer', c.footer),
        ]:
            x, y = widget.to_window(*widget.pos)
            controls[name] = {
                'x': x,
                'y': y,
                'width': widget.width,
                'height': widget.height,
                'inside_window': x >= -1
                and y >= -1
                and x + widget.width <= Window.width + 1
                and y + widget.height <= Window.height + 1,
            }
        self.old_geometry = {
            'window': list(Window.size),
            'size': size,
            'font': font,
            'controls': controls,
        }
        (out / 'baseline_geometry.json').write_text(
            json.dumps(self.old_geometry, indent=2) + '\n',
            encoding='utf-8',
            newline='\n',
        )
        self.capture_view(out, 'unchanged_old_layout')
        reachable = (
            all(v['inside_window'] for v in controls.values())
            and controls['list']['height'] >= 100
        )
        assert reachable, ('D1C_H01_LAYOUT', self.old_geometry)


app = OldLayoutProbe()
app.run()
raw = app.result
specific = raw['status'] == 'FAIL' and 'D1C_H01_LAYOUT' in raw.get('stacktrace', '')
(out / 'BASELINE_H01_COUNTERPROBE.json').write_text(
    json.dumps(
        {
            'status': 'PASS_EXPECTED_OLD_LAYOUT_FAILURE'
            if specific
            else 'STOP_NOT_SPECIFICALLY_REPRODUCED',
            'source_head': BASE,
            'driver_head': driver_head,
            'raw_contract_result': raw,
            'geometry': getattr(app, 'old_geometry', None),
        },
        indent=2,
    )
    + '\n',
    encoding='utf-8',
    newline='\n',
)
assert specific, ('STOP: H01 not specifically reproduced; no product fix allowed', raw)
