"""Mix fast placement with full refresh at an earlier plan key."""

from copy import deepcopy
import pytest
from nte_gear_optimizer_app import console_plans as C
from nte_gear_optimizer_app.console_action_snapshot import ConsoleActionSnapshot
from nte_gear_optimizer_app.console_presentation import ConsolePresentation
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
from test_d5c_card_reuse import stock, uncached


@pytest.mark.parametrize(
    'transition', ['clear', 'copy_return', 'filter_return', 'reload']
)
def test_earlier_plan_full_refresh_recomputes_mutated_rows(transition):
    catalog = load_extended_catalog()
    records = stock(catalog, 'B')
    plan = C.new_plan('AKANE')
    original = deepcopy(plan)
    archived = set()
    view = ConsolePresentation(catalog)
    rows = view.rows(plan, records, archived)
    entries = view.entries(rows)
    fast = ConsoleActionSnapshot(
        view, rows, entries, plan, records, archived, None, None, None
    )
    row = next(r for r in rows if r['fits'])
    record = row['record']
    assert (
        C.set_piece(
            plan, record, *C.possible_places(plan, record['id'], row['shape_id'])[0]
        )
        is None
    )
    fast.update(plan, None)
    if transition == 'copy_return':
        temporary = C.new_plan('AKANE')
        view.entries(view.rows(temporary, records, archived))
    elif transition == 'filter_return':
        view.entries(view.rows(plan, records, archived, type_filter='II'))
    elif transition == 'reload':
        records = deepcopy(records)
    plan = original
    actual_rows = view.rows(plan, records, archived)
    actual = view.entries(actual_rows)
    expected, cards = uncached(
        C.module_rows(plan, records, archived), catalog, records, archived, plan, None
    )
    assert actual == expected
    assert view.cards == cards
