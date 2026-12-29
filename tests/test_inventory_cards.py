from copy import deepcopy
import json
from pathlib import Path

import pytest
from nte_gear_optimizer_app.inventory_cards import card, card_text, equipped_index
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
from nte_gear_optimizer_app.console_plans import geometry

F = Path(__file__).parent / 'fixtures/inventory_2c2/inventory_examples'


def record(name):
    return json.loads((F / name).read_bytes())['records'][0]


@pytest.mark.parametrize('shape_id', list(geometry()['shapes']))
def test_all_shapes_are_visible_and_never_rename_source(shape_id):
    rec = record('01_module.json')
    rec['native_shape_id']['value'] = shape_id
    old = deepcopy(rec)
    data = card(rec, load_extended_catalog())
    assert data['title'] == 'Modul Typ ' + geometry()['shapes'][shape_id]['module_type']
    assert data['shape'] == geometry()['shapes'][shape_id]['cells']
    assert data['badge'] == 'S +20'
    assert 'ANG 84' in data['main']
    assert rec['id'] not in card_text(data)
    assert rec == old


def test_cartridge_unit_once_and_ark_values_present():
    catalog = load_extended_catalog()
    cart = card(record('02_cartridge.json'), catalog)
    assert 'ANG 37,5 %' in cart['main']
    assert 'ANG %' not in card_text(cart)
    ark = card(record('03_ark.json'), catalog)
    assert 'ANG 31' in ark['main']
    assert any('Mixing 1' in text for text in ark['substats'])
    assert 'A Stufe 1' == ark['badge']


def test_zero_is_visible_and_incomplete_piece_is_editable():
    rec = record('01_module.json')
    rec['native_shape_id']['value'] = None
    rec['native_shape_id']['state'] = 'UNKNOWN'
    rec['main_stats']['STAT_ATK']['value']['value'] = '0'
    rec['substats'] = []
    data = card(rec, load_extended_catalog())
    assert 'ANG 0' in data['main']
    assert 'Form fehlt' in data['missing']
    assert 'Nebenwerte fehlen noch' in data['missing']


def test_carrier_is_equipped_only_and_not_archived():
    piece = record('01_module.json')

    def assignment(identifier, relationship):
        return {
            'id': identifier,
            'record_type': 'ASSIGNMENT',
            'item_id': piece['id'],
            'relationship': relationship,
            'character_id': {'state': 'KNOWN', 'value': 'AKANE'},
        }

    rows = [
        assignment('planned', 'PLANNED'),
        assignment('archived', 'EQUIPPED'),
        assignment('live', 'EQUIPPED'),
    ]
    catalog = load_extended_catalog()
    assert equipped_index(rows[:1], catalog) == {}
    result = equipped_index(rows, catalog, ['archived'])
    assert result[piece['id']] == ['bei Akane Rin']
    assert card(piece, catalog, result)['carrier'] == ['bei Akane Rin']


def test_identical_cards_are_distinct_without_piece_numbers():
    from nte_gear_optimizer_app.inventory_cards import distinguish

    rec = record('01_module.json')
    catalog = load_extended_catalog()
    cards = distinguish(
        {'PRIVATE_ONE': card(rec, catalog), 'PRIVATE_TWO': card(rec, catalog)}
    )
    assert cards['PRIVATE_ONE']['title'].endswith('Nr. 1')
    assert cards['PRIVATE_TWO']['title'].endswith('Nr. 2')
    assert 'PRIVATE_ONE' not in card_text(cards['PRIVATE_ONE'])


def test_volatile_card_cache_isolation_checksum_language_and_catalog(monkeypatch):
    from nte_gear_optimizer_app.inventory_cards import CardIndex
    from nte_gear_optimizer_app.inventory_canonical import seal
    import nte_gear_optimizer_app.inventory_cards as module

    catalog = load_extended_catalog()
    row = record('01_module.json')
    calls = []
    original = module.card

    def counted(*args, **kwargs):
        calls.append(True)
        return original(*args, **kwargs)

    monkeypatch.setattr(module, 'card', counted)
    index = CardIndex()
    before = deepcopy(row)
    assert index.warm([row], catalog, language='de') == {'prepared': 1, 'uncached': 0}
    shown = index.get(row, catalog, {row['id']: ['bei Test']}, language='de')
    shown['title'] += ' Nr. 2'
    shown['main'].append('UI-only')
    again = index.get(row, catalog, language='de')
    assert len(calls) == 1 and again == original(row, catalog, language='de')
    assert row == before and not again['carrier']
    changed = deepcopy(row)
    changed['main_stats']['STAT_ATK']['value']['value'] = '0'
    changed = seal(changed)
    assert 'ANG 0' in index.get(changed, catalog, language='de')['main']
    index.get(changed, catalog, language='en')
    index.get(changed, deepcopy(catalog), language='en')
    assert len(calls) == 4


def test_optional_card_warmup_never_rejects_unrelated_records():
    from nte_gear_optimizer_app.inventory_cards import CardIndex

    catalog = load_extended_catalog()
    index = CardIndex()
    bad = {'record_type': 'MODULE', 'id': 'invalid fixture', 'main_stats': None}
    good = record('01_module.json')
    assert index.warm([bad, good, {'record_type': 'ASSIGNMENT'}], catalog) == {
        'prepared': 1,
        'uncached': 1,
    }
    assert index.get(good, catalog) == card(good, catalog)


def test_ark_type_card_uses_existing_approved_canonical_name():
    row = record('03_ark.json')
    catalog = load_extended_catalog()
    target = next(r for r in catalog['Arks'] if r['ArkID'] == row['ark_id']['value'])
    target['ArkType'] = 'Synthesis'
    result = card(row, catalog)
    assert any('Typ Condensate' in text for text in result['substats'])
    assert target['ArkType'] == 'Synthesis'
