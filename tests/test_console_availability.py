"""Visible availability is an actual layout promise, including placed pieces."""

from nte_gear_optimizer_app import console_plans as C
from test_console_plans import item


def test_placed_piece_without_any_valid_position_is_not_reported_as_fitting():
    plan = C.new_plan('AKANE')
    records = [item(str(i)) for i in range(10)]
    for i, record in enumerate(records):
        assert C.set_piece(plan, record, 2 if i < 5 else 4, i % 5 + 1) is None
    plan['mask_id'] = 'CONSOLE_MASK_TYPE_1'
    blocked = records[5]
    assert C.possible_places(plan, blocked['id'], 'SHAPE_VERTICAL_2') == []
    row = next(
        r for r in C.module_rows(plan, records) if r['record']['id'] == blocked['id']
    )
    assert row['fits'] is False
