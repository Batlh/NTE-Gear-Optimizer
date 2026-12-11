"""Adapter conformance: source facts, scope, snapshots and no new scoring."""

from copy import deepcopy
from decimal import Decimal, localcontext
import json
from pathlib import Path

import pytest
from nte_gear_optimizer_app.inventory_adapter import adapt_piece, reference_status
from nte_gear_optimizer_app.inventory_draft import fact, stat
from nte_gear_optimizer_app.numeric_domains import NUMERIC_FIELDS
from nte_gear_optimizer_app import comparison_storage as S
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
from nte_gear_optimizer_app.viewmodel import ComparisonViewModel

F = Path(__file__).parent / 'fixtures/inventory_2c2/inventory_examples'
PROFILE = {
    'ProfileType': 'DAMAGE',
    'ScalingStat': 'ANG',
    'DamageElementStatID': 'STAT_ANIMA_DMG',
}


@pytest.fixture
def module():
    return json.loads((F / '01_module.json').read_bytes())['records'][0]


def adapt(record, profile=PROFILE):
    return adapt_piece(record, profile, input_fields=NUMERIC_FIELDS, slot='x')


def test_module_main_plus_unlocked_sub_and_no_silent_zero(module):
    before = deepcopy(module)
    r = adapt(module)
    assert r['inputs']['ScaleDirect'] == '116'
    assert r['inputs']['CritRatePP'] == '4'
    assert r['inputs']['CritDamagePP'] == '8'
    assert r['inputs']['UniversalPP'] is None
    assert module == before
    assert r['reference']['item_checksum'] == module['checksum']
    assert r['reference']['input_snapshot'] == r['inputs']


def test_inactive_subslots_preserved_not_consumed(module):
    module['enhancement_level']['value'] = 0
    r = adapt(module)
    assert r['inputs']['ScaleDirect'] == '84'
    assert r['inputs']['CritRatePP'] is None
    assert module['substats'][2]['value']['value'] == '4'


def test_unknown_irrelevant_hp_does_not_block_atk_or_crit(module):
    module['main_stats']['STAT_HP']['value'] = fact()
    r = adapt(module)
    assert r['inputs']['ScaleDirect'] == '116' and r['inputs']['CritRatePP'] == '4'
    module['main_stats']['STAT_ATK']['value'] = fact()
    r = adapt(module)
    assert r['inputs']['ScaleDirect'] is None and r['inputs']['CritRatePP'] == '4'


def test_no_guessed_cycle_alias(module):
    module['substats'][0]['stat_id']['value'] = 'STAT_CYCLE'
    module['substats'][0]['value']['value'] = '20'
    module['substats'][0]['unit']['value'] = 'FLAT'
    r = adapt(module)
    assert r['inputs']['CycleIntensity'] is None
    assert any(
        'STAT_CYCLE' in line and 'nicht in diesen Vergleich' in line
        for line in r['notes']
    )


def test_element_only_with_explicit_profile_stat_identity():
    record = json.loads((F / '02_cartridge.json').read_bytes())['records'][0]
    record['main_stat'] = stat('STAT_ANIMA_DMG', value='37.5')
    assert adapt(record)['inputs']['ElementPP'] == '37.5'
    assert (
        adapt(record, {**PROFILE, 'DamageElementStatID': 'STAT_COSMOS_DMG'})['inputs'][
            'ElementPP'
        ]
        is None
    )


def test_ark_white_base_is_not_flat_piece_attack():
    record = json.loads((F / '03_ark.json').read_bytes())['records'][0]
    record['level'] = fact()
    record['ascension_stage'] = fact()
    r = adapt(record)
    assert r['inputs']['ScaleDirect'] is None
    assert r['inputs']['CritRatePP'] == '8'
    assert any('Ark-Grundwert' in line for line in r['notes'])


def test_exact_transport_sum_does_not_use_default_decimal_precision(module):
    module['main_stats']['STAT_ATK']['value']['value'] = '0.' + '1' * 80
    module['substats'][0]['value']['value'] = '0.' + '2' * 80
    r = adapt(module)
    assert r['inputs']['ScaleDirect'] == '0.' + '3' * 80
    module['main_stats']['STAT_ATK']['value']['value'] = '9' * 120
    module['substats'][0]['value']['value'] = '9' * 120
    r = adapt(module)
    assert r['inputs']['ScaleDirect'] is None
    assert any('Eingabegrenze' in line for line in r['notes'])


def test_changed_archived_manual_snapshot_status_never_mutates_inputs(module):
    r = adapt(module)
    before = deepcopy(r['inputs'])
    assert (
        reference_status(r['reference'], [module], set(), before)
        == 'Inventar-Schnappschuss unverändert'
    )
    changed = deepcopy(module)
    changed['checksum'] = 'a' * 64
    assert (
        reference_status(r['reference'], [changed], set(), before)
        == 'Inventarstück geändert'
    )
    assert (
        reference_status(r['reference'], [changed], {module['id']}, before)
        == 'Stück entfernt'
    )
    assert reference_status(r['reference'], [], set(), before) == 'Stück entfernt'
    assert r['inputs'] == before


def test_reference_roundtrip_named_export_without_core_state_fields(tmp_path, module):
    catalog = load_extended_catalog()
    vm = ComparisonViewModel(catalog)
    vm.current = {'ScaleDirect': '2560'}
    r = adapt(module)
    vm.item_x = deepcopy(r['inputs'])
    store = S.ComparisonStore(tmp_path, catalog, '2C-2')
    store.save_current(vm, edited=True)
    current = deepcopy(store.current)
    current['inventory_refs'] = {'x': r['reference']}
    store.commit(current=S.seal(current), replace_current=True)
    store.save_current(vm, edited=True)
    store.save_named(vm, 'Inventarvergleich', edited=True)
    imported = S.import_records(store.export(), catalog)['records'][0]
    assert imported['inventory_refs']['x'] == r['reference']
    assert imported['state']['current']['ScaleDirect'] == '2560'
    assert 'inventory_refs' not in imported['state']
    target = ComparisonViewModel(catalog)
    S.restore(target, imported['state'])
    assert target.item_x == r['inputs']


def test_invalid_reference_does_not_discard_independent_manual_values(tmp_path, module):
    catalog = load_extended_catalog()
    vm = ComparisonViewModel(catalog)
    vm.current = {'ScaleDirect': '2560'}
    record = S.make_record(vm, 'Manuell', S.data_stamp(catalog))
    record['inventory_refs'] = {'x': {'item_id': 'bad'}}
    checked, ignored = S.validate_record(S.seal(record), catalog)
    assert checked['state']['current']['ScaleDirect'] == '2560'
    assert 'inventory_refs' not in checked
    assert any('Inventarbezug' in line for line in ignored)


@pytest.mark.parametrize('slot', ['x', 'y'])
def test_review_take_only_part_preserves_totals_and_other_part(tmp_path, module, slot):
    from nte_gear_optimizer_app.persistence import PersistenceController
    from types import SimpleNamespace

    class Clock:
        def __init__(self):
            self.events = []

        def schedule_once(self, callback, delay):
            event = SimpleNamespace(callback=callback, canceled=False)
            event.cancel = lambda: setattr(event, 'canceled', True)
            self.events.append(event)
            return event

    catalog = load_extended_catalog()
    vm = ComparisonViewModel(catalog)
    vm.current = {'ScaleDirect': '2560', 'CritRatePP': '45', 'CritDamagePP': '100'}
    vm.item_x = {'ScaleDirect': '10'}
    vm.item_y = {'ScaleDirect': '20'}
    totals = deepcopy(vm.current)
    other = deepcopy(vm.item_y if slot == 'x' else vm.item_x)
    controller = PersistenceController(
        tmp_path,
        vm,
        '2C-2',
        Clock(),
        lambda: False,
        lambda *a, **k: None,
        lambda _: None,
    )
    result = adapt_piece(module, PROFILE, input_fields=NUMERIC_FIELDS, slot=slot)
    future = controller.adopt_inventory(slot, result, lambda _: None)
    future.result(timeout=10)
    assert vm.current == totals
    assert (vm.item_y if slot == 'x' else vm.item_x) == other
    assert getattr(vm, 'item_' + slot) == result['inputs']
    assert controller.store.current['state']['current'] == totals
    assert controller.store.current['inventory_refs'][slot] == result['reference']
    with pytest.raises(ValueError):
        controller.adopt_inventory('current', result, lambda _: None)
    assert vm.current == totals
    controller.stop()
