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
# The 412x500 home-page settings entry is outside the console's scope. Open
# through the normal visible 412x860 page, then perform a real native resize
# before every low-window console assertion and interaction. Keep target paths.
prefix = prefix.replace(
    "width, height = map(int, size.split('x'))",
    "width, height = map(int, size.split('x'))\nif (width, height) == (412, 500): width, height = 412, 860",
)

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

    def visible_rect(self, widget):
        c = self.inventory_menu.console
        x, y = widget.to_window(*widget.pos)
        vx, vy = c.viewport.to_window(*c.viewport.pos)
        left = max(0, x, vx)
        bottom = max(0, y, vy)
        right = min(Window.width, x + widget.width, vx + c.viewport.width)
        top = min(Window.height, y + widget.height, vy + c.viewport.height)
        return left, bottom, max(0, right - left), max(0, top - bottom)

    def reveal_widget(self, widget):
        # Low windows intentionally use the delivered outer viewport. A window
        # move cannot turn a negative client coordinate into an app control.
        import ctypes

        c = self.inventory_menu.console
        for attempt in range(16):
            x, y = widget.to_window(*widget.pos)
            vx, vy, vw, vh = self.visible_rect(c.viewport)
            assert vw >= 4 and vh >= 40, 'Outer viewport must actually be visible'
            if y >= vy + 2 and y + widget.height <= vy + vh - 2:
                return
            direction = -1 if y < vy + 2 else 1
            point = (vx + vw - 2, vy + vh / 2)
            yield from self.position_gesture(point, point)
            ns['pointer'](*point)
            ctypes.windll.user32.mouse_event(0x0800, 0, 0, direction * 120, 0)
            self.evidence.append(
                {
                    'case': 'CI_REAL_OUTER_SCROLL_REVEAL',
                    'attempt': attempt,
                    'target_before': [x, y, widget.width, widget.height],
                    'viewport': [vx, vy, vw, vh],
                }
            )
            yield 0.15
        raise AssertionError(
            'Console control not reachable through real outer scrolling'
        )

    def wheel(self, scroll, ticks):
        import ctypes

        yield from self.reveal_widget(scroll)
        x, y, w, h = self.visible_rect(scroll)
        assert w >= 40 and h >= 40
        point = (x + w / 2, y + h / 2)
        yield from self.position_gesture(point, point)
        ns['pointer'](*point)
        ctypes.windll.user32.mouse_event(0x0800, 0, 0, ticks * 120, 0)
        yield 0.35

    def row(self, c, exclude=None):
        sx, sy, sw, sh = self.visible_rect(c.selector)
        for identifier, name, widget in c.selector.rendered_rows():
            x, y = widget.to_window(*widget.pos)
            low, high = max(y, sy), min(y + widget.height, sy + sh)
            left, right = max(x, sx), min(x + widget.width, sx + sw)
            if identifier != exclude and high - low >= 40 and right - left >= 40:
                return identifier, ((left + right) / 2, (low + high) / 2)
        return None

    def shape_filter(self, c, value):
        yield from self.reveal_widget(c.config_button)
        self.click(c.config_button)
        yield 0.3
        yield from self.action('Form filtern')
        yield from self.wait(
            lambda: (
                self.active_selector is not None
                and any(
                    key == value
                    for key, _, _ in self.active_selector[2].rendered_rows()
                )
            ),
            'Filter selector actual rows ready',
        )
        selector = self.active_selector[2]
        wanted = next(w for key, _, w in selector.rendered_rows() if key == value)
        self.click(wanted)
        yield from self.wait(
            lambda: c.popup is not None and c.shape_filter == value,
            'Selected form filter',
        )
        yield 0.3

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
        if size == '412x500':
            Window.size = (412, 500)
            yield 0.6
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
        # Selection, tap and drag use native OS input at every required size.
        from nte_gear_optimizer_app import console_plans as C

        yield from self.shape_filter(c, 'SHAPE_HORIZONTAL_2')
        yield from self.reveal_widget(c.selector)
        first = self.row(c)
        assert first is not None
        identifier, point = first
        yield from self.tap_point(*point)
        assert c.selected == identifier
        yield from self.tap_point(*point)
        assert c.selected is None
        yield from self.tap_point(*point)
        assert c.selected == identifier
        yield from self.reveal_widget(c.board)
        yield from self.tap_point(*self.cell(2, 1))
        assert C.placement(c.plan, identifier)['row'] == 2
        yield from self.reveal_widget(c.board)
        yield from self.drag(self.cell(2, 1), self.cell(3, 1))
        assert C.placement(c.plan, identifier)['row'] == 3
        assert c.selected is None
        assert all(
            'Gewählt' not in name and w.state == 'normal'
            for _, name, w in c.selector.rendered_rows()
        )
        self.evidence.append(
            {
                'case': 'D1C_TAP_DESELECT_PLACE_DRAG',
                'status': 'PASS',
                'size': size,
                'font': font,
            }
        )
        # Select a different unplaced A, then drag the already placed B.
        for _ in range(8):
            second = self.row(c, identifier)
            if second:
                break
            yield from self.wheel(c.selector, -1)
        assert second is not None
        other, point = second
        yield from self.tap_point(*point)
        assert c.selected == other
        yield from self.reveal_widget(c.board)
        yield from self.drag(self.cell(3, 1), self.cell(4, 1))
        assert C.placement(c.plan, identifier)['row'] == 4
        assert C.placement(c.plan, other) is None
        self.evidence.append({'case': 'D1C_DRAG_B_WITH_A_SELECTED', 'status': 'PASS'})
        # Non-empty state and active selection/filter survive resizing.
        row = self.row(c, identifier)
        assert row
        yield from self.tap_point(*row[1])
        assert c.selected == row[0]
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
        # End selection by a genuine repeat tap, then open a piece menu.
        yield from self.reveal_widget(c.selector)
        current = next(
            (entry for entry in c.selector.rendered_rows() if entry[0] == c.selected),
            None,
        )
        if current:
            sx, sy, sw, sh = self.visible_rect(c.selector)
            x, y = current[2].to_window(*current[2].pos)
            lo, hi = max(y, sy), min(y + current[2].height, sy + sh)
            assert hi - lo >= 10, 'Selected row not reachable after resize'
            yield from self.tap_point(x + current[2].width / 2, (lo + hi) / 2)
            yield 0.3
        assert c.selected is None
        before_remove = (
            id(c.board),
            id(c.selector),
            id(c.selector.pool),
            tuple(id(w) for w in c.selector.pool),
        )
        yield from self.reveal_widget(c.board)
        yield from self.tap_point(*self.cell(4, 1))
        yield from self.action('Aus Plan entfernen')
        yield from self.wait(
            lambda: c.popup is not None and C.placement(c.plan, identifier) is None,
            'Piece removed',
        )
        assert (
            id(c.board),
            id(c.selector),
            id(c.selector.pool),
            tuple(id(w) for w in c.selector.pool),
        ) == before_remove
        self.evidence.append(
            {'case': 'D1C_REMOVE_RETAINS_BOARD_LIST_POOL', 'status': 'PASS'}
        )
        before = deepcopy(c.plan)
        yield from self.wheel(c.selector, -2)
        assert c.selector.scroll_y < 1
        yield from self.shape_filter(c, None)
        assert c.selector.scroll_y == 1
        self.evidence.append({'case': 'D1C_NEW_FILTER_TOP', 'status': 'PASS'})
        # Return from an actual menu must retain board/list and existing pool.
        yield from self.reveal_widget(c.plan_button)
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
