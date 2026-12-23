"""Actual UI handler methods with fake pointers; native CI is separate."""

import ast
from pathlib import Path
from types import SimpleNamespace as NS
import pytest
from nte_gear_optimizer_app import console_plans as C
from test_console_plans import item


def handler(name):
    tree = ast.parse(
        (
            Path(__file__).parents[1] / 'src/nte_gear_optimizer_app/console_widgets.py'
        ).read_text(encoding='utf-8')
    )
    cls = next(
        n
        for n in tree.body
        if isinstance(n, ast.ClassDef) and n.name == 'ConsoleTouchRoot'
    )
    method = next(
        n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == name
    )
    ns = {'C': C}
    exec(
        compile(
            ast.Module(body=[method], type_ignores=[]), 'actual_touch_handler', 'exec'
        ),
        ns,
    )
    return ns[name]


def tap(plan, record, cell, return_owner=False):
    calls = []

    def drop(identifier, row, col):
        calls.append(('drop', row, col))
        return C.set_piece(plan, record, row, col)

    controller = NS(
        plan=plan,
        selected=record['id'],
        selector=None,
        board=NS(collide_point=lambda *p: True, anchor=lambda p: cell),
        drop=drop,
        record=lambda identifier: record,
        shape=lambda record: C.fact_value(record['native_shape_id']),
        piece_actions=lambda identifier: calls.append(('menu', identifier)),
        notice='',
        footer=NS(text=''),
        emit=lambda *a, **k: None,
    )
    root = NS(controller=controller, drag=None, pending=None, cancel=lambda *a: None)
    touch = NS(pos=(10, 10), uid='pointer', ud={}, grab=lambda *a: None)
    handler('on_touch_down')(root, touch)
    if root.pending:
        handler('on_touch_up')(root, touch)
    return (controller, calls) if return_owner else calls


@pytest.mark.parametrize('case', ['corner', 'zigzag', 'overlap'])
def test_review_h01_real_handler(case):
    plan = C.new_plan('AKANE')
    if case == 'corner':
        plan['mask_id'] = 'CONSOLE_MASK_TYPE_2'
        other = item('other', 'SHAPE_HORIZONTAL_2')
        assert C.set_piece(plan, other, 2, 2) is None
        record = item('chosen', 'SHAPE_CORNER_4')
        target = (2, 3)
        cell = (2, 4)
    elif case == 'zigzag':
        plan['mask_id'] = 'CONSOLE_MASK_TYPE_1'
        record = item('chosen', 'SHAPE_ZIGZAG_1')
        target = (1, 3)
        cell = (1, 4)
    else:
        plan['mask_id'] = 'CONSOLE_MASK_TYPE_2'
        record = item('chosen', 'SHAPE_HORIZONTAL_2')
        assert C.set_piece(plan, record, 3, 2) is None
        target = (3, 3)
        cell = (3, 3)
    assert (
        C.candidate_issue(
            plan, record['id'], C.fact_value(record['native_shape_id']), *target
        )
        is None
    )
    calls = tap(plan, record, cell)
    assert calls == [('drop', *target)], calls
    placed = C.placement(plan, record['id'])
    assert (placed['row'], placed['column']) == target


def test_all_48_empty_shape_mask_combinations_and_500_seeded_states():
    import random
    from copy import deepcopy

    rng = random.Random(20261223)
    combinations = [
        (m, s) for m in C.geometry()['masks'] for s in C.geometry()['shapes']
    ]
    for index in range(548):
        mask, shape = combinations[index % 48]
        plan = C.new_plan()
        plan['mask_id'] = mask
        if index >= 48:
            for other in range(rng.randrange(1, 9)):
                other_shape = rng.choice(list(C.geometry()['shapes']))
                record = item('other' + str(other), other_shape)
                places = C.possible_places(plan, record['id'], other_shape)
                if places:
                    assert C.set_piece(plan, record, *rng.choice(places)) is None
        chosen = item('chosen', shape)
        expected = set(C.possible_places(plan, 'chosen', shape))
        reached = set()
        mapping = C.tap_places(plan, 'chosen', shape)
        for cell, target in mapping.items():
            assert cell in C.occupied(shape, *target)
            copy = deepcopy(plan)
            calls = tap(copy, chosen, cell)
            assert calls == [('drop', *target)]
            assert C.candidate_issue(plan, 'chosen', shape, *target) is None
            reached.add(target)
        assert reached == expected, (mask, shape, reached, expected)


def test_selected_piece_invalid_tap_never_opens_other_module_menu():
    plan = C.new_plan('AKANE')
    plan['mask_id'] = 'CONSOLE_MASK_TYPE_2'
    chosen = item('chosen')
    assert tap(plan, chosen, (1, 1)) == []
    assert plan['placements'] == []


def test_selected_piece_does_not_mutate_plan_on_pointer_down():
    plan = C.new_plan('AKANE')
    plan['mask_id'] = 'CONSOLE_MASK_TYPE_2'
    chosen = item('chosen', 'SHAPE_HORIZONTAL_2')
    assert C.set_piece(plan, chosen, 3, 2) is None
    calls = []
    controller = NS(
        plan=plan,
        selected='chosen',
        selector=None,
        board=NS(collide_point=lambda *p: True, anchor=lambda p: (3, 3)),
        record=lambda i: chosen,
        shape=lambda r: 'SHAPE_HORIZONTAL_2',
        drop=lambda *a: calls.append(a),
        notice='',
        footer=NS(text=''),
    )
    root = NS(controller=controller, drag=None, pending=None)
    touch = NS(pos=(10, 10), uid='pointer', ud={}, grab=lambda *a: None)
    assert handler('on_touch_down')(root, touch) is True
    assert calls == []
    assert root.pending is not None


@pytest.mark.parametrize(
    'dx,dy,expected', [(1, 0, (3, 3)), (-1, 0, (3, 1)), (0, 1, (2, 2)), (0, -1, (4, 2))]
)
def test_selected_existing_piece_full_gesture_preserves_grab(dx, dy, expected):
    import math

    tree = ast.parse(
        (
            Path(__file__).parents[1] / 'src/nte_gear_optimizer_app/console_widgets.py'
        ).read_text(encoding='utf-8')
    )
    source = next(
        n
        for n in tree.body
        if isinstance(n, ast.ClassDef) and n.name == 'ConsoleTouchRoot'
    )
    source.body = [
        n
        for n in source.body
        if isinstance(n, ast.FunctionDef)
        and n.name in {'on_touch_down', 'on_touch_move', 'on_touch_up', 'begin', 'move'}
    ]
    source.bases = []
    ns = {
        'C': C,
        'dp': lambda x: x,
        'hypot': math.hypot,
        'Window': NS(add_widget=lambda w: None),
        'touch_slop_policy': lambda: {'window_px': 5},
    }
    exec(
        compile(
            ast.Module(body=[source], type_ignores=[]), 'actual_full_gesture', 'exec'
        ),
        ns,
    )
    root = ns['ConsoleTouchRoot']()
    plan = C.new_plan('AKANE')
    plan['mask_id'] = 'CONSOLE_MASK_TYPE_2'
    chosen = item('chosen', 'SHAPE_HORIZONTAL_2')
    assert C.set_piece(plan, chosen, 3, 2) is None
    calls = []

    def drop(identifier, row, col):
        calls.append((row, col))
        assert C.set_piece(plan, chosen, row, col) is None

    root.controller = NS(
        plan=plan,
        selected='chosen',
        selector=None,
        board=NS(
            width=100,
            collide_point=lambda *a: True,
            anchor=lambda p: (3, 3),
            origin=lambda row, col: ((col - 1) * 20, (5 - row) * 20),
        ),
        record=lambda i: chosen,
        shape=lambda r: 'SHAPE_HORIZONTAL_2',
        drop=drop,
        emit=lambda *a, **k: None,
        app=NS(debug=NS(frame_profiler=NS(begin=lambda: None))),
    )
    root.pending = root.drag = None
    root.preview = NS(cells=[], redraw=lambda: None, opacity=0)

    def cancel(reason):
        root.pending = root.drag = None

    root.cancel = cancel
    touch = NS(pos=(50, 50), x=50, y=50, uid='pointer', ud={}, grab=lambda *a: None)
    assert root.on_touch_down(touch) is True
    assert calls == []
    touch.x += dx * 20
    touch.y += dy * 20
    touch.pos = (touch.x, touch.y)
    assert root.on_touch_move(touch) is True
    assert calls == []
    assert root.on_touch_up(touch) is True
    assert calls == [expected]


@pytest.mark.parametrize(
    'cell,expected', [((1, 1), 'Feld gesperrt'), ((2, 1), 'Feld belegt')]
)
def test_selected_invalid_cell_names_the_concrete_reason(cell, expected):
    plan = C.new_plan('AKANE')
    plan['mask_id'] = 'CONSOLE_MASK_TYPE_2'
    assert C.set_piece(plan, item('other', 'SHAPE_HORIZONTAL_2'), 2, 1) is None
    chosen = item('chosen', 'SHAPE_HORIZONTAL_2')
    owner, calls = tap(plan, chosen, cell, return_owner=True)
    assert calls == []
    assert owner.selected == 'chosen'
    assert owner.notice == expected
