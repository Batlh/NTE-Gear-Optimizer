"""Hosted real-pointer D stock, stable identity and fresh-row differential oracle."""

from pathlib import Path
import json, os, sys

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
root = Path.cwd()
size, font = sys.argv[1:]
sys.path[:0] = [str(root / 'tools'), str(root / 'ci/phase2d4')]
from windows_desktop import prepare_ci_desktop

desktop = prepare_ci_desktop()
source = root / 'ci/phase2d5c/benchmark_windows.py'
raw = source.read_text(encoding='utf-8').split('\napp = Probe()')[0]
os.environ.update(NTE_D5C_PROBE_SIZE=size, NTE_D5C_PROBE_FONT=font)
out = root / 'build/d5c_middle' / f'{size}_{font}'
sys.argv = [
    str(source),
    str(root),
    str(out),
    str(root / 'build/d5c_shared_fixtures'),
    'differential',
]
ns = {'__file__': str(source), '__name__': '_d5c_middle'}
exec(compile(raw, str(source), 'exec'), ns)
Base, Window = ns['Probe'], ns['Window']
from nte_gear_optimizer_app import console_plans as C
from nte_gear_optimizer_app.inventory_card_widgets import InventoryCardRow
import weakref


class Probe(Base):
    def build(self):
        # The differential oracle owns detached widget trees. Keep them alive
        # until after debug-hook teardown, just like live pool rows, so Kivy's
        # pending weak triggers do not outlive their artificial oracle owners.
        self.oracle_rows = []
        return super().build()

    def finish(self):
        self.result['differential_evidence'] = self.evidence
        self.result['line_count_changes'] = getattr(self, 'line_changes', 0)
        super().finish()

    def seed(self, group):
        return super().seed('D')

    def fresh_rows(self, selector=None):
        selector = selector or self.inventory_menu.console.selector
        for index, row in selector.rows.items():
            name, identifier = selector.entries[index]
            fresh = InventoryCardRow(size_hint=(None, None))
            self.oracle_rows.append(fresh)
            fresh.size = row.size
            fresh.pos = row.pos
            fresh.refresh_view_attrs(
                selector,
                index,
                {
                    'value': identifier,
                    'name': name,
                    'owner': weakref.ref(selector),
                    'text': name,
                },
            )
            assert row.value == fresh.value and row.name == fresh.name
            assert (
                row.size == fresh.size
                and row.opacity == fresh.opacity
                and row.disabled == fresh.disabled
            )
            assert row.state == fresh.state == 'normal' and not row.press_valid
            assert row.glyph.cells == fresh.glyph.cells
            for key, part in row.parts.items():
                other = fresh.parts[key]
                assert (
                    part.text,
                    part.color,
                    part.pos,
                    part.size,
                    part.texture_size,
                ) == (
                    other.text,
                    other.color,
                    other.pos,
                    other.size,
                    other.texture_size,
                ), (identifier, key, part.text, other.text)
                assert part.texture_size[1] <= part.height + 0.01
            fresh.clear_widgets()

    def unchanged_anchor(self, before):
        after = self.inventory_menu.console.selector.viewport_anchor()
        assert before[0] == after[0] and abs(before[1] - after[1]) <= 2, (before, after)

    def visible_point(self, widget):
        c = self.inventory_menu.console
        x, y = widget.to_window(*widget.pos)
        left, bottom, right, top = x, y, x + widget.width, y + widget.height
        for viewport in (c.selector, c.viewport):
            vx, vy = viewport.to_window(*viewport.pos)
            left, bottom = max(left, vx), max(bottom, vy)
            right, top = min(right, vx + viewport.width), min(top, vy + viewport.height)
        bottom, top = max(0, bottom), min(Window.height, top)
        return (
            ((left + right) / 2, (bottom + top) / 2)
            if right - left >= 8 and top - bottom >= 8
            else None
        )

    def finger_identity(self, point, identifier):
        matches = []
        for key, _, row in self.inventory_menu.console.selector.rendered_rows():
            x, y = row.to_window(*row.pos)
            if x <= point[0] <= x + row.width and y <= point[1] <= y + row.height:
                matches.append(key)
        assert matches == [identifier], (identifier, matches)

    def recycle(self):
        import ctypes

        selector = self.inventory_menu.console.selector
        x, y = selector.to_window(selector.center_x, selector.center_y)
        yield from self.position_gesture((x, y), (x, y))
        self.pointer(x, y)
        yield 0.05
        initial = selector.viewport_anchor()
        initial_ids = {i for i, _, _ in selector.rendered_rows()}
        for _ in range(12):
            ctypes.windll.user32.mouse_event(0x0800, 0, 0, (-120) & 0xFFFFFFFF, 0)
            yield 0.025
        yield 0.2
        assert initial_ids != {i for i, _, _ in selector.rendered_rows()}, (
            'Actual OS wheel must recycle the pool'
        )
        self.fresh_rows()
        for _ in range(12):
            ctypes.windll.user32.mouse_event(0x0800, 0, 0, 120, 0)
            yield 0.025
        yield 0.2
        self.fresh_rows()
        # The wheel return is a real input, not a row callback or data dispatch.
        self.evidence.append(
            {
                'recycle_via_os_wheel': True,
                'before': initial,
                'after': selector.viewport_anchor(),
            }
        )

    def scenarios(self):
        yield 0.3
        self.inventory_menu.ensure(lambda: None)
        yield from self.wait(
            lambda: (
                self.inventory_menu.store is not None
                and not self.inventory_menu.loading
            ),
            'Loaded D',
            60,
        )
        yield from self.ensure_console()
        c = self.inventory_menu.console
        selector = c.selector
        extent = max(0, len(selector.entries) * selector.stride - selector.height)
        selector.scroll_y = 1 - 350 * selector.stride / max(1, extent)
        yield 0.2
        self.line_changes = 0
        for position in (350, 349, 351):
            identifier = selector.entries[position][1]
            widget = next(
                (w for key, _, w in selector.rendered_rows() if key == identifier), None
            )
            if widget is None or self.visible_point(widget) is None:
                selector.restore_anchor((identifier, 2))
                yield 0.15
                widget = next(
                    w for key, _, w in selector.rendered_rows() if key == identifier
                )
            point = self.visible_point(widget)
            assert point is not None, 'Requested D row must be visibly tappable'
            yield from self.tap(*point)
            yield from self.wait(
                lambda: c.selected == identifier, 'Native selection in D middle'
            )
            yield 0.08
            selected_height = widget.parts['notes'].texture_size[1]
            selected_lines = len(widget.parts['notes']._label._cached_lines)
            anchor = selector.viewport_anchor()
            target = C.possible_places(
                c.plan, identifier, c.shape(c.record(identifier))
            )[0]
            cells = sorted(C.occupied(c.shape(c.record(identifier)), *target))
            x, y = self.cell(*min(cells))
            self.arm('D', position, 'place', identifier, cells, False)
            yield from self.tap(x, y, True)
            yield from self.completed()
            yield 0.08
            self.unchanged_anchor(anchor)
            self.finger_identity(point, identifier)
            self.fresh_rows()
            placed_height = (
                next(w for key, _, w in selector.rendered_rows() if key == identifier)
                .parts['notes']
                .texture_size[1]
            )
            placed_lines = len(
                next(w for key, _, w in selector.rendered_rows() if key == identifier)
                .parts['notes']
                ._label._cached_lines
            )
            if selected_lines != placed_lines:
                self.line_changes += 1
            self.evidence.append(
                {
                    'case': 'D_MIDDLE_PLACE',
                    'position': position,
                    'selected_note_height': selected_height,
                    'placed_note_height': placed_height,
                    'selected_lines': selected_lines,
                    'placed_lines': placed_lines,
                    'line_count_changed': selected_lines != placed_lines,
                }
            )
            self.capture_view(out, 'placed_' + str(position))
            yield from self.tap(x, y)
            yield from self.wait(
                lambda: (
                    self.active_debug and 'Aus Plan entfernen' in self.active_debug[1]
                ),
                'Placed module menu',
            )
            button = self.active_debug[1]['Aus Plan entfernen']
            xx, yy = button.to_window(button.center_x, button.center_y)
            self.arm('D', position, 'remove', identifier, cells, False)
            yield from self.tap(xx, yy, True)
            yield from self.completed()
            yield 0.08
            self.unchanged_anchor(anchor)
            self.finger_identity(point, identifier)
            self.fresh_rows()
            yield from self.recycle()
            self.capture_view(out, 'removed_' + str(position))
        self.evidence.append(
            {
                'case': 'REAL_STATUS_LINE_COUNT_CHANGE',
                'changes': self.line_changes,
                'size': size,
                'font': font,
            }
        )
        # The contract requires at least one real line-count change across
        # this viewport matrix, not specifically in the smallest viewport.
        # The workflow asserts the sum after every mandatory size has passed.


app = Probe()
app.run()
assert app.result['status'] == 'PASS', app.result
