"""Actual drag-handler methods, without Kivy/window creation."""

import ast
from pathlib import Path
from types import SimpleNamespace as NS
import sys

sys.path.insert(0, str(Path(__file__).parents[1] / 'tests'))
import pytest
from nte_gear_optimizer_app import console_plans as C
from test_console_plans import item


def method(name):
    t = ast.parse(
        (
            Path(__file__).parents[1] / 'src/nte_gear_optimizer_app/console_widgets.py'
        ).read_text(encoding='utf-8')
    )
    c = next(
        n
        for n in t.body
        if isinstance(n, ast.ClassDef) and n.name == 'ConsoleTouchRoot'
    )
    m = next(n for n in c.body if isinstance(n, ast.FunctionDef) and n.name == name)
    ns = {'C': C, 'dp': lambda x: x}
    exec(
        compile(ast.Module(body=[m], type_ignores=[]), 'actual_drag_handler', 'exec'),
        ns,
    )
    return ns[name]


def moved(shape, dx, dy):
    plan = C.new_plan('AKANE')
    plan['mask_id'] = 'CONSOLE_MASK_TYPE_2'
    record = item('chosen', shape)
    assert C.set_piece(plan, record, 3, 2) is None
    unit = 20
    board = NS(width=100, origin=lambda row, col: ((col - 1) * unit, (5 - row) * unit))
    controller = NS(
        board=board, plan=plan, record=lambda i: record, shape=lambda r: shape
    )
    preview = NS(cells=C.geometry()['shapes'][shape]['cells'], redraw=lambda: None)
    root = NS(
        controller=controller,
        drag={'id': 'chosen', 'grid': True, 'anchor': (3, 2), 'start': (0, 0)},
        preview=preview,
    )
    method('move')(root, NS(x=dx * unit, y=dy * unit))
    return root.drag['target']


@pytest.mark.parametrize(
    'dx,dy,expected', [(1, 0, (3, 3)), (-1, 0, (3, 1)), (0, 1, (2, 2)), (0, -1, (4, 2))]
)
def test_existing_grid_grab_moves_exactly_one_cell(dx, dy, expected):
    assert moved('SHAPE_HORIZONTAL_2', dx, dy) == expected


def test_diagonal_one_cell_snap_is_allowed():
    assert moved('SHAPE_VERTICAL_2', 4, 2) == (2, 5)


def test_long_hold_without_motion_only_selects():
    calls = []
    controller = NS(
        drop=lambda *a: calls.append(('drop', a)),
        select_piece=lambda i, **kwargs: calls.append(('select', i, kwargs['toggle'])),
    )
    root = NS(
        controller=controller,
        drag={'id': 'chosen', 'touch': NS(uid='one'), 'target': (4, 1), 'moved': False},
        cancel=lambda reason: calls.append(('cancel', reason)),
    )
    assert method('on_touch_up')(root, NS(uid='one', ud={})) is True
    assert calls == [('cancel', 'FINISHED'), ('select', 'chosen', False)]
