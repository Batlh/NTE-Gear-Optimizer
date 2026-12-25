"""Actual console methods, tested without launching a local UI."""

import ast
from pathlib import Path
from types import SimpleNamespace as NS
import pytest
from nte_gear_optimizer_app import console_plans as C
from test_console_tap_review import handler
from test_console_plans import item


def method(file, cls, name, extra=None):
    path = Path(__file__).parents[1] / 'src/nte_gear_optimizer_app' / file
    tree = ast.parse(path.read_text(encoding='utf-8'))
    nodes = (
        tree.body
        if cls is None
        else next(
            n.body for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls
        )
    )
    node = next(n for n in nodes if isinstance(n, ast.FunctionDef) and n.name == name)
    scope = extra or {}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), 'exec'), scope)
    return scope[name]


@pytest.mark.parametrize(
    'width,height',
    [
        (900, 700),
        (700, 900),
        (1280, 720),
        (412, 860),
        (412, 500),
        (320, 640),
        (320, 200),
    ],
)
def test_actual_board_extent_reserves_a_whole_row_and_full_controls(width, height):
    # 98% modal, 8dp padding,4dp gaps, 52/60/48 controls,100dp row.
    reserve = 16 + 16 + 52 + 60 + 48 + 100
    available = width * 0.98 - 16
    side, extent = method('console_viewport.py', None, 'board_extent')(
        available, height * 0.98, reserve, 240
    )
    assert side <= available and side >= min(240, available)
    assert extent >= height * 0.98 and extent - side >= reserve - 1e-8
    if (width, height) == (412, 860):
        assert side / 5 >= 60


def test_tap_again_deselects_and_refreshes_markers():
    record = item('one', 'SHAPE_HORIZONTAL_2')
    calls = []
    owner = NS(
        selected='one',
        record=lambda _: record,
        shape=lambda _: C.fact_value(record['native_shape_id']),
        notice='',
        refresh=lambda: calls.append('refresh'),
        footer=NS(text=''),
        assignment_notice=lambda _: None,
    )
    method('console_menu.py', 'ConsoleMenu', 'select_piece', {'C': C})(owner, 'one')
    assert (
        owner.selected is None
        and calls == ['refresh']
        and 'Auswahl beendet' in owner.footer.text
    )


def test_filter_changes_start_at_top_unchanged_filter_keeps_position():
    show = []
    owner = NS(
        shape_filter=None,
        list_scroll_y=0.4,
        selector=NS(scroll_y=0.4),
        show=lambda: show.append(True),
    )
    run = method('console_menu.py', 'ConsoleMenu', 'set_filter')
    run(owner, 'shape_filter', 'SHAPE_HORIZONTAL_2')
    assert owner.list_scroll_y == owner.selector.scroll_y == 1
    owner.list_scroll_y = owner.selector.scroll_y = 0.3
    run(owner, 'shape_filter', 'SHAPE_HORIZONTAL_2')
    assert owner.list_scroll_y == owner.selector.scroll_y == 0.3


def test_selected_a_does_not_own_drag_that_begins_on_b():
    calls = []
    pending = {
        'touch': NS(uid=1),
        'start': (0, 0),
        'grid': True,
        'id': 'A',
        'selected_tap': (2, 2),
        'drag_piece': {'item_id': 'B', 'row': 2, 'column': 2},
    }
    owner = NS(
        drag=None,
        pending=pending,
        begin=lambda: calls.append('begin'),
        cancel=lambda reason: calls.append(reason),
    )
    touch = NS(uid=1, x=100, y=0)
    run = method(
        'console_widgets.py',
        'ConsoleTouchRoot',
        'on_touch_move',
        {
            'hypot': __import__('math').hypot,
            'touch_slop_policy': lambda: {'window_px': 8},
        },
    )
    assert run(owner, touch) is True
    assert (
        owner.pending['id'] == 'B'
        and owner.pending['anchor'] == (2, 2)
        and calls == ['begin']
    )
    owner.pending['drag_piece'] = None
    calls.clear()
    assert run(owner, touch) is True and calls == ['EMPTY_GRID_DRAG']


def test_stationary_hold_keeps_selection_but_tap_toggles():
    record = item('one', 'SHAPE_HORIZONTAL_2')
    owner = NS(
        selected='one',
        record=lambda _: record,
        shape=lambda _: C.fact_value(record['native_shape_id']),
        notice='',
        refresh=lambda: None,
        footer=NS(text=''),
        assignment_notice=lambda _: None,
    )
    run = method('console_menu.py', 'ConsoleMenu', 'select_piece', {'C': C})
    run(owner, 'one', toggle=False)
    assert owner.selected == 'one'
    run(owner, 'one')
    assert owner.selected is None


def test_second_finger_cancels_drag_without_a_drop():
    calls = []
    controller = NS(selected='A')
    owner = NS(
        controller=controller,
        drag={'touch': NS(uid='first')},
        pending=None,
        cancel=lambda reason: calls.append(reason),
    )
    touch = NS(uid='second')
    run = method('console_widgets.py', 'ConsoleTouchRoot', 'on_touch_down', {'C': C})
    assert run(owner, touch) is True
    assert calls == ['SECOND_FINGER'] and controller.selected == 'A'
