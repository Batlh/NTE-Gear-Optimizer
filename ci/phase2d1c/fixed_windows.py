"""CI-only real OS-pointer matrix for 2D-1c layout and retained editor."""

import json
import os
from pathlib import Path
import subprocess
import sys

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
root = Path.cwd()
if len(sys.argv) == 1:
    codes = []
    for size in ['900x700', '700x900', '1280x720', '412x860', '412x500', '320x640']:
        for font in ['1', '1.3']:
            codes.append(
                subprocess.run(
                    [sys.executable, __file__, size, font], check=False, timeout=420
                ).returncode
            )
    assert codes == [0] * 12, codes
    raise SystemExit(0)
size, font = sys.argv[1:]
os.environ.update(KIVY_METRICS_DENSITY='1', KIVY_METRICS_FONTSCALE=font)
source = root / 'tools/d1_console_windows.py'
sys.path.insert(0, str(root / 'tools'))
sys.argv = [str(source), size, font]
prefix = source.read_text(encoding='utf-8').split('\napp = ConsoleProbe()')[0]
prefix = prefix.replace('build/d1_console_windows', 'build/d1c_fixed_windows')
ns = {'__file__': str(source), '__name__': '_d1c_real_windows'}
exec(compile(prefix, str(source), 'exec'), ns)
Base, Window, out = ns['ConsoleProbe'], ns['Window'], ns['out']


class FixedConsoleProbe(Base):
    def geometry(self, c):
        return {
            name: {
                'rect': [*w.to_window(*w.pos), *w.size],
                'inside': (
                    lambda x, y: (
                        x >= -1
                        and y >= -1
                        and x + w.width <= Window.width + 1
                        and y + w.height <= Window.height + 1
                    )
                )(*w.to_window(*w.pos)),
            }
            for name, w in [
                ('plan', c.plan_button),
                ('character', c.config_button),
                ('board', c.board),
                ('list', c.selector),
                ('footer', c.footer),
            ]
        }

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
            lambda: c.popup is not None and c.selector.rows, 'Console opened'
        )
        yield 0.4
        initial = self.geometry(c)
        if c.root.height <= c.viewport.height + 1:
            assert all(v['inside'] for v in initial.values()), initial
        else:
            # Genuine OS wheel on the outer edge, no programmatic scroll_to.
            import ctypes

            x, y = c.viewport.to_window(c.viewport.right - 2, c.viewport.center_y)
            yield from self.position_gesture((x, y), (x, y))
            ns['pointer'](x, y)
            for _ in range(8):
                ctypes.windll.user32.mouse_event(0x0800, 0, 0, -120, 0)
                yield 0.06
            assert c.viewport.scroll_y < 0.99, 'Outer low-window overflow not reachable'
            self.capture_view(out, 'low_window_bottom')
            for _ in range(8):
                ctypes.windll.user32.mouse_event(0x0800, 0, 0, 120, 0)
                yield 0.06
        assert c.selector.height >= 100 - 1e-6
        assert c.board.width / 5 >= 48 - 1e-6
        if size == '412x860':
            assert c.board.width / 5 >= 60
        self.capture_view(out, 'fixed_layout')
        # Resize is an actual window operation, preserving model and controls.
        from copy import deepcopy

        before = deepcopy(c.plan)
        objects = (id(c.board), id(c.selector), tuple(id(w) for w in c.selector.pool))
        selected = c.selected
        filters = (c.shape_filter, c.type_filter)
        original = tuple(Window.size)
        Window.size = (900, 700) if original != (900, 700) else (700, 900)
        yield 0.5
        assert (
            c.plan == before
            and c.selected == selected
            and (c.shape_filter, c.type_filter) == filters
        )
        assert id(c.board) == objects[0] and id(c.selector) == objects[1]
        Window.size = original
        yield 0.5
        # Return from an actual menu must retain board/list and existing pool.
        self.click(c.plan_button)
        yield 0.3
        yield from self.action('Zurück')
        yield 0.3
        assert id(c.board) == objects[0] and id(c.selector) == objects[1]
        assert all(w in tuple(id(v) for v in c.selector.pool) for w in objects[2])
        assert c.plan == before
        self.evidence.append(
            {
                'case': 'D1C_LAYOUT_RESIZE_REUSE',
                'status': 'PASS',
                'size': size,
                'font': font,
                'initial': initial,
                'board_and_list_retained': True,
            }
        )
        (out / 'FIXED_LAYOUT.json').write_text(
            json.dumps(self.evidence, indent=2) + '\n', encoding='utf-8', newline='\n'
        )


app = FixedConsoleProbe()
app.run()
assert app.result['status'] == 'PASS', app.result
