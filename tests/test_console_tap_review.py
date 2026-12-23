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


def tap(plan, record, cell):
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
    return calls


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
