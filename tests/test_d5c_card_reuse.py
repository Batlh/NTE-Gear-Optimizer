"""Differential oracle: uncached 2D-5b rendering, independently recomputed."""

from collections import Counter
from copy import deepcopy
import importlib.util
from pathlib import Path
import random

from nte_gear_optimizer_app import console_plans as C
from nte_gear_optimizer_app.console_presentation import ConsolePresentation
from nte_gear_optimizer_app.inventory_cards import (
    card,
    card_parts,
    card_text,
    distinguish,
    equipped_index,
)
from nte_gear_optimizer_app.inventory_canonical import seal
from nte_gear_optimizer_app.inventory_draft import fact
from nte_gear_optimizer_app.game_names import selected_language, select_language
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog


def stock(catalog, group):
    path = Path(__file__).parents[1] / 'ci/phase2d5c/fixtures.py'
    spec = importlib.util.spec_from_file_location('d5c_synthetic_records', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.records(catalog, group)


def uncached(rows, catalog, records, archived, plan, selected):
    # Original 2D-5b order: construct base cards, disambiguate, append state.
    carriers = equipped_index(records, catalog, archived)
    cards = distinguish(
        {r['record']['id']: card(r['record'], catalog, carriers) for r in rows}
    )
    placed = {p['item_id'] for p in plan['placements']}
    entries = []
    for row in rows:
        identifier = row['record']['id']
        state = (
            'im Plan'
            if identifier in placed
            else 'passt noch'
            if row['fits']
            else 'kein Platz'
        )
        if identifier == selected:
            state = 'Gewählt · ' + state
        data = cards[identifier]
        if row['equipped_here'] and not data['carrier']:
            data['missing'].append('hier ausgerüstet')
        data['missing'].append(state)
        entries.append((card_text(data), identifier))
    return entries, cards


def test_one_changed_piece_rebuilds_one_card_and_preserves_every_other_object():
    catalog = load_extended_catalog()
    data = stock(catalog, 'A')
    p = ConsolePresentation(catalog)
    plan = C.new_plan('AKANE')
    p.entries(p.rows(plan, data))
    previous = dict(p.cards)
    target = data[350]
    shape = target['native_shape_id']['value']
    C.set_piece(plan, target, *C.possible_places(plan, target['id'], shape)[0])
    rows = p.rows(plan, data)
    actual = p.entries(rows)
    assert p.preparation_stats == {
        'base_prepared': 0,
        'cards_changed': 1,
        'cards_reused': 699,
    }
    assert all(
        p.cards[key] is old for key, old in previous.items() if key != target['id']
    )
    expected, cards = uncached(rows, catalog, data, set(), plan, None)
    assert actual == expected and p.cards == cards


def test_seeded_mutation_sequence_matches_uncached_renderer_after_every_change():
    language = selected_language()
    try:
        catalog = load_extended_catalog()
        full = stock(catalog, 'D')
        ids = {r['id'] for r in full[:80]}
        data = deepcopy(
            full[:80]
            + [
                r
                for r in full
                if r['record_type'] == 'ASSIGNMENT' and r['item_id'] in ids
            ]
        )
        p = ConsolePresentation(catalog)
        plan = C.new_plan('AKANE')
        archived = set()
        selected = shape_filter = type_filter = None
        rng = random.Random(205030)
        covered = Counter()
        measured_versions = {}
        shapes = list(C.geometry()['shapes'])
        for i in range(512):
            operation = i % 12
            module = rng.choice([r for r in data if r['record_type'] == 'MODULE'])
            identifier = module['id']
            if operation == 0:
                select_language('de' if rng.randrange(2) else 'en')
            elif operation == 1:
                module['main_stats']['STAT_ATK']['value'] = fact(
                    str(rng.randrange(1, 1000))
                )
                module.update(seal(module))
            elif operation == 2:
                if identifier in archived:
                    archived.remove(identifier)
                else:
                    archived.add(identifier)
            elif operation == 3:
                selected = identifier if selected != identifier else None
            elif operation == 4:
                plan = C.new_plan('AKANE' if rng.randrange(2) else 'CHAR_AKANE_RIN')
            elif operation == 5:
                shape_filter = rng.choice([None] + shapes)
            elif operation == 6:
                type_filter = rng.choice([None, 'II', 'III', 'IV'])
            elif operation == 7:
                shape = module['native_shape_id']['value']
                places = C.possible_places(plan, identifier, shape)
                if places:
                    C.set_piece(plan, module, *places[0])
            elif operation == 8:
                plan['placements'] = []
            elif operation == 9:
                # Reload: new objects, same values; duplicate numbering and order must agree.
                data = deepcopy(data)
                rng.shuffle(data)
            elif operation == 10:
                assignment = next(
                    (r for r in data if r['record_type'] == 'ASSIGNMENT'), None
                )
                if assignment:
                    assignment['character_id'] = fact(
                        'ADLER' if rng.randrange(2) else 'AKANE'
                    )
                    assignment.update(seal(assignment))
            else:
                # Remove and restore one record without changing its identity.
                pos = data.index(module)
                removed = data.pop(pos)
                p.entries(
                    p.rows(plan, data, archived, shape_filter, type_filter), selected
                )
                data.insert(pos, removed)
            rows = p.rows(plan, data, archived, shape_filter, type_filter)
            actual = p.entries(rows, selected)
            expected, cards = uncached(rows, catalog, data, archived, plan, selected)
            assert actual == expected and p.cards == cards, (i, operation)
            # A reused measurement token must always mean exactly the same
            # uncached text/shape, across all twelve kinds of mutation.
            for identifier, card_data in cards.items():
                version = p.height_keys[identifier]
                signature = (
                    tuple(card_parts(card_data).items()),
                    tuple(map(tuple, card_data['shape'])),
                )
                assert measured_versions.setdefault(version, signature) == signature
            assert len(p.card_cache) <= 4096 and len(p.final_cache) <= 4096
            covered[operation] += 1
        assert len(covered) == 12
    finally:
        select_language(language)


def test_catalog_replacement_invalidates_display_versions_without_integer_id_reuse():
    catalog = load_extended_catalog()
    full = stock(catalog, 'D')
    data = full[:10] + [
        r
        for r in full
        if r['record_type'] == 'ASSIGNMENT' and r['item_id'] == full[0]['id']
    ]
    plan = C.new_plan('AKANE')
    p = ConsolePresentation(catalog)
    p.entries(p.rows(plan, data))
    before = dict(p.height_keys)
    for iteration in range(3):
        p.catalog = deepcopy(catalog)
        if iteration % 2 == 0:
            p.catalog[
                'Characters'
            ] = []  # Missing names must not retain an old carrier label.
        rows = p.rows(plan, data)
        actual = p.entries(rows)
        expected, cards = uncached(rows, p.catalog, data, set(), plan, None)
        assert actual == expected and p.cards == cards
        assert all(p.height_keys[key] != before[key] for key in before)
        before = dict(p.height_keys)
