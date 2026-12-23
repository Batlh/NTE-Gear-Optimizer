"""A mask switch must mark only affected placements, never all pieces."""

import ast
from pathlib import Path
from types import SimpleNamespace
from nte_gear_optimizer_app import console_plans as C
from test_console_plans import item


def test_invalid_placement_does_not_mark_independent_valid_piece():
    plan = C.new_plan('AKANE')
    records = [item(str(n)) for n in range(10)]
    for i, record in enumerate(records):
        assert C.set_piece(plan, record, 2 if i < 5 else 4, i % 5 + 1) is None
    plan['mask_id'] = 'CONSOLE_MASK_TYPE_1'
    tree = ast.parse(
        (
            Path(__file__).parents[1] / 'src/nte_gear_optimizer_app/console_menu.py'
        ).read_text(encoding='utf-8')
    )
    cls = next(
        n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'ConsoleMenu'
    )
    node = next(
        n
        for n in cls.body
        if isinstance(n, ast.FunctionDef) and n.name == 'placement_warning'
    )
    ns = {'C': C}
    exec(
        compile(
            ast.Module(body=[node], type_ignores=[]), 'actual_placement_warning', 'exec'
        ),
        ns,
    )
    obj = SimpleNamespace(plan=plan, _summary=C.plan_summary(plan, records))
    assert obj._summary['layout_issue'] is not None
    # Approved type1 mask blocks (4,1)/(5,1); item5 spans those cells.
    assert C.occupied('SHAPE_VERTICAL_2', 4, 1) == [(4, 1), (5, 1)]
    assert ns['placement_warning'](obj, '5') is True
    assert ns['placement_warning'](obj, '0') is False
