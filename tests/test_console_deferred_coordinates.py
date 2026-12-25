"""Actual scheduled hold path across Kivy's transient touch coordinates."""

import ast
from math import hypot
from pathlib import Path
from types import SimpleNamespace as NS
import pytest
from nte_gear_optimizer_app import console_plans as C
from test_console_plans import item


@pytest.mark.parametrize(
    'width,height', [(320, 640), (375, 667), (390, 844), (412, 860), (430, 932)]
)
@pytest.mark.parametrize('movement', [0, 25])
def test_scheduled_hold_keeps_down_coordinate_frame(width, height, movement):
    path = Path(__file__).parents[1] / 'src/nte_gear_optimizer_app/console_widgets.py'
    cls = next(
        v
        for v in ast.parse(path.read_text(encoding='utf-8')).body
        if isinstance(v, ast.ClassDef) and v.name == 'ConsoleTouchRoot'
    )
    cls.body = [
        v
        for v in cls.body
        if isinstance(v, ast.FunctionDef)
        and v.name in {'on_touch_down', 'begin', 'begin_deferred'}
    ]
    scheduled = []
    offset = (width * 0.01, height * 0.01)

    class Base:
        def on_touch_down(self, touch):
            return True

    class Touch:
        uid = 'held'
        ud = {}

        def __init__(self):
            self.pos = (100, 100)
            self.stack = []

        @property
        def x(self):
            return self.pos[0]

        @property
        def y(self):
            return self.pos[1]

        def grab(self, widget):
            pass

        def push(self):
            self.stack.append(self.pos)

        def pop(self):
            self.pos = self.stack.pop()

    def transform(touch, widget):
        touch.pos = (touch.x - offset[0], touch.y - offset[1])

    scope = {
        'C': C,
        'BoxLayout': Base,
        'Clock': NS(schedule_once=lambda callback, delay: scheduled.append(callback)),
        'Window': NS(add_widget=lambda w: None, transform_motion_event_2d=transform),
        'hypot': hypot,
        'touch_slop_policy': lambda: {'window_px': 8},
    }
    exec(compile(ast.Module(body=[cls], type_ignores=[]), str(path), 'exec'), scope)
    root = scope['ConsoleTouchRoot']()
    record = item('held', 'SHAPE_HORIZONTAL_2')
    row = NS(width=200, height=100, to_widget=lambda *a, **k: (0, 0))
    selector = NS(
        collide_point=lambda *a: True,
        rendered_rows=lambda: [('held', 'held', row)],
        hold_capture=lambda t: None,
    )
    root.controller = NS(
        board=NS(collide_point=lambda *a: False),
        selector=selector,
        record=lambda i: record,
        shape=lambda r: 'SHAPE_HORIZONTAL_2',
        app=NS(debug=NS(frame_profiler=NS(begin=lambda: None))),
        emit=lambda *a, **k: None,
    )
    root.drag = root.pending = None
    root.preview = NS(cells=[], redraw=lambda: None, opacity=0)
    root.move = lambda t: None
    touch = Touch()
    assert root.on_touch_down(touch) is True and len(scheduled) == 1
    # ConsoleViewport.direct has popped the temporary parent-coordinate frame.
    # A real Clock callback therefore sees Window coordinates, like native CI.
    touch.pos = (100 + offset[0], 100 + offset[1] + movement)
    outside = touch.pos
    scheduled[0](0.35)
    assert root.drag['moved'] is (movement != 0), (
        width,
        height,
        movement,
        root.drag['moved'],
    )
    assert touch.pos == outside, 'Deferred coordinate guard leaked a transformed event'
