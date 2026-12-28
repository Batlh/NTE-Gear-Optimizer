"""Self-drawn cells; retained canvas instructions, no game images or rotation."""

from math import hypot
from time import perf_counter
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Rectangle, Line
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.widget import Widget
from . import console_plans as C
from .inventory_selector import InventorySelector
from .recycled_selector import SelectorRow
from .touch_slop import touch_slop_policy


class ShapeGlyph(Widget):
    def __init__(self, cells=(), **kwargs):
        super().__init__(**kwargs)
        self.cells = list(cells)
        self.rectangles = []
        with self.canvas:
            Color(0.44, 0.8, 0.44, 1)
            for _ in range(25):
                self.rectangles.append(Rectangle(size=(0, 0)))
        self.bind(pos=self.redraw, size=self.redraw)
        self.redraw()

    def redraw(self, *_):
        rows = max([r for r, c in self.cells] or [1])
        cols = max([c for r, c in self.cells] or [1])
        unit = min(self.width / cols, self.height / rows)
        for index, rectangle in enumerate(self.rectangles):
            if index < len(self.cells):
                r, c = self.cells[index]
                rectangle.pos = (self.x + (c - 1) * unit, self.top - r * unit)
                rectangle.size = (max(0, unit - dp(2)), max(0, unit - dp(2)))
            else:
                rectangle.size = (0, 0)


class ConsoleModuleRow(SelectorRow):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._nte_diagnostic_label = 'Konsolenmodul'
        self.halign = 'left'
        self.padding = (dp(56), dp(4), dp(8), dp(4))
        self.glyph = ShapeGlyph(size_hint=(None, None), size=(dp(40), dp(40)))
        self.add_widget(self.glyph)
        self.bind(pos=self._icon, size=self._icon)
        self._icon()

    def _icon(self, *_):
        self.glyph.pos = (self.x + dp(8), self.center_y - dp(20))
        # Full row width: asymmetric padding alone reserves the icon gutter.
        # Subtracting the gutter here too made long labels overflow at 130%.
        self.text_size = (max(dp(1), self.width), None)

    def refresh_view_attrs(self, rv, index, data):
        result = super().refresh_view_attrs(rv, index, data)
        shape = rv.shape_for(data['value'])
        self.glyph.cells = C.geometry()['shapes'].get(shape, {}).get('cells', [])
        self.glyph.redraw()
        return result


class ConsoleModuleList(InventorySelector):
    # Console rows reserve a shape gutter and have their own proven stride.
    # Generic inventory text measurement must never replace this geometry.
    measure_text_geometry = False

    def __init__(self, entries, callback, controller, **kwargs):
        self.controller = controller
        super().__init__(entries, None, callback, controller.app.debug, **kwargs)
        self.stride = dp(104)
        self._geometry_trigger()

    def make_row(self):
        return ConsoleModuleRow(size_hint=(None, None))

    def shape_for(self, identifier):
        return self.controller.row_by_id.get(identifier, {}).get('shape_id')

    def hold_capture(self, touch):
        if self._touch is touch:
            touch.ungrab(self)
            self._touch = None
        self.do_scroll_y = False
        if self.effect_y:
            self.effect_y.cancel()


class ConsoleBoard(Widget):
    def __init__(self, controller, **kwargs):
        self.controller = controller
        self.entries = []
        super().__init__(size_hint=(None, None), size=(dp(240), dp(240)), **kwargs)
        self.bind(pos=self.redraw, size=self.redraw)

    def anchor(self, point):
        x, y = point
        unit = self.width / 5
        return 5 - int((y - self.y) // unit), 1 + int((x - self.x) // unit)

    def origin(self, row, col):
        unit = self.width / 5
        return self.x + (col - 1) * unit, self.top - row * unit

    def redraw(self, *_):
        self.canvas.clear()
        plan = self.controller.plan
        if plan is None:
            return
        allowed = C.usable(plan['mask_id']) or set()
        placed = {
            cell: p['item_id']
            for p in plan['placements']
            for cell in C.occupied(p['shape_id'], p['row'], p['column'])
        }
        highlight = set()
        if self.controller.selected:
            record = self.controller.record(self.controller.selected)
            if record:
                highlight = set(
                    C.tap_places(plan, record['id'], self.controller.shape(record))
                )
        with self.canvas:
            for row in range(1, 6):
                for col in range(1, 6):
                    x, y = self.origin(row, col)
                    unit = self.width / 5
                    cell = (row, col)
                    identifier = placed.get(cell)
                    if cell not in allowed:
                        Color(0.2, 0.2, 0.24, 1)
                    elif cell in highlight:
                        Color(0.5, 0.7, 0.25, 1)
                    elif identifier:
                        Color(0.23, 0.52, 0.33, 1)
                    else:
                        Color(0.12, 0.16, 0.21, 1)
                    Rectangle(
                        pos=(x + dp(1), y + dp(1)), size=(unit - dp(2), unit - dp(2))
                    )
                    Color(0.7, 0.75, 0.8, 1)
                    Line(rectangle=(x, y, unit, unit), width=dp(0.6))
                    if cell not in allowed:
                        Line(
                            points=[
                                x + dp(7),
                                y + dp(7),
                                x + unit - dp(7),
                                y + unit - dp(7),
                            ],
                            width=dp(1.3),
                        )
                        Line(
                            points=[
                                x + dp(7),
                                y + unit - dp(7),
                                x + unit - dp(7),
                                y + dp(7),
                            ],
                            width=dp(1.3),
                        )
                    if identifier and self.controller.placement_warning(identifier):
                        Color(1, 0.55, 0.18, 1)
                        Line(
                            rectangle=(
                                x + dp(4),
                                y + dp(4),
                                unit - dp(8),
                                unit - dp(8),
                            ),
                            width=dp(2),
                        )

            for placed_module in plan['placements']:
                cells = set(
                    C.occupied(
                        placed_module['shape_id'],
                        placed_module['row'],
                        placed_module['column'],
                    )
                )
                edges = []
                for row, col in cells:
                    x, y = self.origin(row, col)
                    u = self.width / 5
                    for neighbor, points in [
                        ((row - 1, col), [x, y + u, x + u, y + u]),
                        ((row + 1, col), [x, y, x + u, y]),
                        ((row, col - 1), [x, y, x, y + u]),
                        ((row, col + 1), [x + u, y, x + u, y + u]),
                    ]:
                        if neighbor not in cells:
                            edges.append(points)
                Color(0.02, 0.03, 0.04, 1)
                for points in edges:
                    Line(points=points, width=dp(3))
                selected = placed_module['item_id'] == self.controller.selected
                Color(1, 1, 1, 1) if selected else Color(0.8, 0.85, 0.9, 1)
                for points in edges:
                    Line(points=points, width=dp(1.5) if selected else dp(0.7))


class ConsoleTouchRoot(BoxLayout):
    """Observe original touch before ScrollView; hold is cancelled by a swipe."""

    def __init__(self, controller, **kwargs):
        self.controller = controller
        self.pending = None
        self.drag = None
        self.hold = None
        super().__init__(orientation='vertical', padding=dp(8), spacing=dp(4), **kwargs)
        self.preview = ShapeGlyph(size_hint=(None, None), size=(dp(72), dp(72)))
        self.preview.opacity = 0

    def cancel(self, reason='CANCELLED'):
        if self.hold:
            self.hold.cancel()
            self.hold = None
        if self.drag:
            profiler = self.controller.app.debug.frame_profiler
            rows = list(profiler.rows)
            self.controller.last_drag_profile = {
                'columns': profiler.columns,
                'rows': rows,
                'scope': 'Actual FrameProfiler Window draw/flip hooks during console drag; no screenshot during performance gesture.',
            }
            draw = [
                row[profiler.columns.index('draw_dispatch_ms')]
                for row in rows
                if row[profiler.columns.index('draw_dispatch_ms')] is not None
            ]
            self.controller.emit(
                'console_drag_profile',
                frames=len(rows),
                draw_max_ms=max(draw) if draw else None,
            )
        state = self.drag or self.pending
        if state:
            state['touch'].ungrab(self)
            self.controller.emit('console_drag_cancel', reason=reason)
        self.drag = self.pending = None
        self.preview.opacity = 0
        if self.preview.parent:
            self.preview.parent.remove_widget(self.preview)
        if self.controller.selector:
            self.controller.selector.do_scroll_y = True
            self.controller.selector.clear_preview()
            for row in self.controller.selector.pool:
                row.state = 'normal'
                row.press_valid = False

    def on_touch_down(self, touch):
        if self.drag or self.pending:
            if touch.uid != (self.drag or self.pending)['touch'].uid:
                self.cancel('SECOND_FINGER')
                return True
        board = self.controller.board
        if board and board.collide_point(*touch.pos):
            row, col = board.anchor(touch.pos)
            if self.controller.selected:
                identifier = self.controller.selected
                record = self.controller.record(identifier)
                shape = self.controller.shape(record) if record else None
                target = C.tap_places(self.controller.plan, identifier, shape).get(
                    (row, col)
                )
                placed = C.placement(self.controller.plan, identifier)
                self.pending = {
                    'touch': touch,
                    'id': identifier,
                    'start': touch.pos,
                    'grid': True,
                    'selected_tap': (row, col),
                    'drag_piece': next(
                        (
                            p
                            for p in self.controller.plan['placements']
                            if (row, col)
                            in C.occupied(p['shape_id'], p['row'], p['column'])
                        ),
                        None,
                    ),
                    'anchor': (placed['row'], placed['column'])
                    if placed
                    else target or (row, col),
                }
                touch.grab(self)
                return True
            p = next(
                (
                    p
                    for p in self.controller.plan['placements']
                    if (row, col) in C.occupied(p['shape_id'], p['row'], p['column'])
                ),
                None,
            )
            if p:
                self.pending = {
                    'touch': touch,
                    'id': p['item_id'],
                    'start': touch.pos,
                    'grid': True,
                    'anchor': (p['row'], p['column']),
                }
                touch.grab(self)
                return True
        selector = self.controller.selector
        if selector and selector.collide_point(*touch.pos):
            for identifier, _, widget in selector.rendered_rows():
                x, y = widget.to_widget(*touch.pos, relative=True)
                if 0 <= x < widget.width and 0 <= y < widget.height:
                    self.pending = {
                        'touch': touch,
                        'id': identifier,
                        'start': touch.pos,
                        'grid': False,
                    }
                    self.hold = Clock.schedule_once(
                        lambda _: self.begin_deferred(), 0.35
                    )
                    break
        return super().on_touch_down(touch)

    def begin_deferred(self):
        if not self.pending:
            return
        touch = self.pending['touch']
        # A Clock callback runs after ConsoleViewport has restored Window
        # coordinates. Re-enter the same parent frame as on_touch_down/move;
        # Kivy also accounts for rotation and keyboard pan here.
        touch.push()
        try:
            Window.transform_motion_event_2d(touch, self)
            self.begin()
        finally:
            touch.pop()

    def begin(self):
        if not self.pending:
            return
        record = self.controller.record(self.pending['id'])
        if (
            record is None
            or self.controller.shape(record) not in C.geometry()['shapes']
        ):
            self.cancel('MISSING_SHAPE')
            return
        self.controller.app.debug.frame_profiler.begin()
        self.drag = self.pending
        self.pending = None
        touch = self.drag['touch']
        touch.grab(self)
        if self.controller.selector:
            self.controller.selector.hold_capture(touch)
        self.preview.cells = C.geometry()['shapes'][self.controller.shape(record)][
            'cells'
        ]
        self.preview.redraw()
        self.drag['moved'] = (
            hypot(touch.x - self.drag['start'][0], touch.y - self.drag['start'][1])
            > touch_slop_policy()['window_px']
        )
        self.preview.opacity = 0.9
        Window.add_widget(self.preview)
        self.controller.emit('console_drag_start')
        self.move(touch)

    def move(self, touch):
        board = self.controller.board
        unit = board.width / 5
        height = max(r for r, c in self.preview.cells) * unit
        if self.drag['grid']:
            start_x, start_y = self.drag['start']
            row = self.drag['anchor'][0] - round((touch.y - start_y) / unit)
            col = self.drag['anchor'][1] + round((touch.x - start_x) / unit)
        else:
            point = (touch.x, touch.y + height + dp(48) - unit / 2)
            row, col = board.anchor(point)
        record = self.controller.record(self.drag['id'])
        shape = self.controller.shape(record)
        places = C.possible_places(self.controller.plan, record['id'], shape)
        if places:
            closest = min(places, key=lambda p: (p[0] - row) ** 2 + (p[1] - col) ** 2)
            if max(abs(closest[0] - row), abs(closest[1] - col)) <= 1:
                row, col = closest
        self.drag['target'] = (row, col)
        width = max(c for r, c in self.preview.cells) * unit
        self.preview.size = (width, height)
        if (
            C.candidate_issue(self.controller.plan, record['id'], shape, row, col)
            is None
        ):
            x, y = board.origin(row, col)
            self.preview.pos = (x, y + unit - height)
        else:
            self.preview.pos = (touch.x - unit / 2, touch.y + dp(48))
        self.preview.redraw()

    def on_touch_move(self, touch):
        if self.drag and touch.uid == self.drag['touch'].uid:
            if (
                hypot(touch.x - self.drag['start'][0], touch.y - self.drag['start'][1])
                > touch_slop_policy()['window_px']
            ):
                self.drag['moved'] = True
            self.move(touch)
            return True
        if self.pending and touch.uid == self.pending['touch'].uid:
            distance = hypot(
                touch.x - self.pending['start'][0], touch.y - self.pending['start'][1]
            )
            if distance > touch_slop_policy()['window_px']:
                if self.pending['grid']:
                    if 'selected_tap' in self.pending:
                        placed = self.pending.get('drag_piece')
                        if placed is None:
                            self.cancel('EMPTY_GRID_DRAG')
                            return True
                        self.pending['id'] = placed['item_id']
                        self.pending['anchor'] = (placed['row'], placed['column'])
                    self.begin()
                    return True
                self.cancel('LIST_SWIPE')
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        if touch.ud.get('nte_console_drop_finished'):
            return True
        if self.drag and touch.uid == self.drag['touch'].uid:
            touch.ud['nte_console_drop_finished'] = True
            target = self.drag.get('target') if self.drag.get('moved') else None
            identifier = self.drag['id']
            self.cancel('FINISHED')
            if target:
                self.controller.drop(identifier, *target)
            else:
                self.controller.select_piece(identifier, toggle=False)
            return True
        if self.pending and touch.uid == self.pending['touch'].uid:
            if self.pending['grid']:
                identifier = self.pending['id']
                selected_tap = self.pending.get('selected_tap')
                self.cancel('TAP')
                if selected_tap is None:
                    self.controller.piece_actions(identifier)
                else:
                    record = self.controller.record(identifier)
                    shape = self.controller.shape(record) if record else None
                    target = C.tap_places(self.controller.plan, identifier, shape).get(
                        selected_tap
                    )
                    if target is not None:
                        self.controller.drop(identifier, *target)
                    else:
                        self.controller.notice = C.tap_rejection_reason(
                            self.controller.plan, identifier, shape, selected_tap
                        )
                        self.controller.footer.text = (
                            self.controller.notice + ' · Werte / Zurück'
                        )
                return True
            if self.hold:
                self.hold.cancel()
                self.hold = None
            self.pending = None
        return super().on_touch_up(touch)
