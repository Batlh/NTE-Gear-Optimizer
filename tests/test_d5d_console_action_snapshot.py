from random import Random
from nte_gear_optimizer_app import console_plans as C
from nte_gear_optimizer_app.console_action_snapshot import ConsoleActionSnapshot
from nte_gear_optimizer_app.console_presentation import ConsolePresentation
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
from test_d5c_card_reuse import stock, uncached


class CountedRecords(list):
    iterations = 0

    def __iter__(self):
        self.iterations += 1
        return super().__iter__()


def prepare(catalog, data, plan, selected=None):
    p = ConsolePresentation(catalog)
    archived = set()
    rows = p.rows(plan, data, archived)
    entries = p.entries(rows, selected)
    return p, ConsoleActionSnapshot(
        p, rows, entries, plan, data, archived, None, None, selected
    )


def test_placement_delta_never_rescans_all_records():
    catalog = load_extended_catalog()
    data = CountedRecords(stock(catalog, 'A'))
    plan = C.new_plan('AKANE')
    p, fast = prepare(catalog, data, plan)
    iterations = data.iterations
    row = data[350]
    position = C.possible_places(plan, row['id'], row['native_shape_id']['value'])[0]
    assert C.set_piece(plan, row, *position) is None
    entries, changed = fast.update(plan, None)
    assert data.iterations == iterations and changed == {row['id']}
    expected, cards = uncached(
        C.module_rows(plan, data), catalog, data, set(), plan, None
    )
    assert entries == tuple(expected) and p.cards == cards
    iterations = data.iterations
    C.remove_piece(plan, row['id'])
    entries, changed = fast.update(plan, None)
    assert data.iterations == iterations and changed == {row['id']}
    expected, cards = uncached(
        C.module_rows(plan, data), catalog, data, set(), plan, None
    )
    assert entries == tuple(expected) and p.cards == cards


def test_200_placement_and_selection_changes_equal_uncached():
    catalog = load_extended_catalog()
    data = stock(catalog, 'D')[:25]
    plan = C.new_plan('AKANE')
    p, fast = prepare(catalog, data, plan)
    rng = Random(20270101)
    for _ in range(200):
        row = rng.choice(data)
        identifier = row['id']
        selected = identifier if rng.randrange(3) == 0 else None
        if C.placement(plan, identifier):
            C.remove_piece(plan, identifier)
        else:
            positions = C.possible_places(
                plan, identifier, row['native_shape_id']['value']
            )
            if positions:
                C.set_piece(plan, row, *rng.choice(positions))
        entries, _ = fast.update(plan, selected)
        expected, cards = uncached(
            C.module_rows(plan, data), catalog, data, set(), plan, selected
        )
        assert entries == tuple(expected) and p.cards == cards
