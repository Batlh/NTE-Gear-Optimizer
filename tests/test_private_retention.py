"""D01 after-proof uses new code and genuinely absent catalog/evidence IDs."""

from copy import deepcopy
import json
from pathlib import Path
import pytest
from nte_gear_optimizer_app import inventory_codec as I
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app import comparison_storage as S
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
from nte_gear_optimizer_app.viewmodel import ComparisonViewModel

F = Path(__file__).parent / 'fixtures/inventory_2c2/inventory_examples'


@pytest.mark.parametrize(
    'kind,key,example,table,column',
    [
        ('ARK', 'ark_id', '03_ark.json', 'current_arks', 'ArkID'),
        ('CARTRIDGE', 'set_id', '02_cartridge.json', 'current_sets', 'SetID'),
    ],
)
def test_new_inventory_id_survives_other_save_and_returns(
    tmp_path, monkeypatch, kind, key, example, table, column
):
    old = load_extended_catalog()
    new = deepcopy(old)
    new['PayloadSHA256'] = 'A' * 64
    old_e = deepcopy(I.evidence())
    new_e = deepcopy(old_e)
    unknown = 'SYNTHETIC_FUTURE_' + kind
    row = deepcopy(new_e[table][0])
    row[column] = unknown
    new_e[table].append(row)
    if kind == 'ARK':
        row = deepcopy(new['Arks'][0])
        row['ArkID'] = unknown
        new['Arks'].append(row)
    future = json.loads((F / example).read_bytes())['records'][0]
    future[key]['value'] = unknown
    future['data_stamp'] = S.data_stamp(new)
    future = S.seal(future)
    known = json.loads((F / '01_module.json').read_bytes())['records'][0]
    monkeypatch.setattr(I, 'evidence', lambda: new_e)
    InventoryStore(tmp_path, new, 'new').commit(records=[known, future])
    monkeypatch.setattr(I, 'evidence', lambda: old_e)
    store = InventoryStore(tmp_path, old, '2D4 without ID').load()
    assert [r['id'] for r in store.records] == [known['id']]
    assert store.held == [future] and not store.read_only
    assert (
        I.validate_file(
            I.export_chunks([future], S.data_stamp(new), 'new')[0], catalog=old
        )['rejected'][0]['code']
        == 'INV-R07'
    )
    store.archive(known['id'])
    again = InventoryStore(tmp_path, old, '2D4 without ID').load()
    assert S.canonical(again.held[0]) == S.canonical(future)
    assert all(
        r['id'] != future['id']
        for p in again.export()
        for r in json.loads(p)['records']
    )
    monkeypatch.setattr(I, 'evidence', lambda: new_e)
    restored = InventoryStore(tmp_path, new, 'later').load()
    assert future in restored.records and not restored.held


def comparison_fixture(tmp_path):
    old = load_extended_catalog()
    new = deepcopy(old)
    new['PayloadSHA256'] = 'B' * 64
    character = deepcopy(new['Characters'][0])
    character['CharacterID'] = 'SYNTHETIC_FUTURE_CHAR'
    new['Characters'].append(character)
    profile = deepcopy(
        next(
            p
            for p in new['Profiles']
            if any(b['BuildProfileID'] == p['BuildProfileID'] for b in new['Branches'])
        )
    )
    profile.update(
        BuildProfileID='SYNTHETIC_FUTURE_PROFILE', CharacterID=character['CharacterID']
    )
    new['Profiles'].append(profile)
    branch = deepcopy(new['Branches'][0])
    branch.update(
        ComparisonBranchID='SYNTHETIC_FUTURE_BRANCH',
        BuildProfileID=profile['BuildProfileID'],
    )
    new['Branches'].append(branch)
    ark = deepcopy(new['Arks'][0])
    ark['ArkID'] = 'SYNTHETIC_FUTURE_ARK'
    new['Arks'].append(ark)
    vm = ComparisonViewModel(new)
    vm.choose_character(character['CharacterID'])
    vm.choose_profile(profile['BuildProfileID'])
    vm.choose_ark(ark['ArkID'])
    vm.branch_id = branch['ComparisonBranchID']
    future = S.make_record(
        vm, 'Synthetic future', S.data_stamp(new), identifier='future-named'
    )
    current = S.make_record(vm, 'Automatisch', S.data_stamp(new), identifier='autosave')
    known_vm = ComparisonViewModel(old)
    known_vm.choose_character('AKANE')
    known = S.make_record(
        known_vm, 'Synthetic known', S.data_stamp(old), identifier='known'
    )
    store = S.ComparisonStore(tmp_path, new, 'new')
    store.commit(records=[known, future], current=current, replace_current=True)
    return old, new, future, current, known, known_vm


def test_new_comparison_and_last_open_survive_other_save(tmp_path):
    old, new, future, current, known, vm = comparison_fixture(tmp_path)
    store = S.ComparisonStore(tmp_path, old, '2D4 without IDs').load()
    assert (
        store.records == [known]
        and store.held_records == [future]
        and store.current is None
        and store.held_current == current
    )
    store.save_named(vm, 'Synthetic known', overwrite=True, edited=True)
    doc = json.loads(store.path.read_bytes())
    assert future in doc['records'] and doc['current'] == current
    # A new current comparison must not consume the old inactive autosave.
    store.save_current(vm, edited=True)
    doc = json.loads(store.path.read_bytes())
    assert future in doc['records'] and current in doc['records']
    restored = S.ComparisonStore(tmp_path, new, 'later').load()
    assert (
        future in restored.records
        and current in restored.records
        and not restored.held_records
    )
    assert restored.current['state']['character_id'] == 'AKANE'
    with pytest.raises(S.StorageError, match='Unbekannte ID'):
        S.validate_record(future, old)


def test_unknown_does_not_hide_structural_corruption(tmp_path):
    old, new, future, current, known, vm = comparison_fixture(tmp_path)
    broken = deepcopy(future)
    broken['state']['step'] = 99
    broken = S.seal(broken)
    store = S.ComparisonStore(tmp_path, new, 'new')
    store.path.write_bytes(
        S.canonical(S.envelope([known, broken], S.data_stamp(new), 'new'))
    )
    loaded = S.ComparisonStore(tmp_path, old, '2D4').load()
    assert loaded.records == [known] and not loaded.held_records
    assert any('Schritt ungültig' in note for note in loaded.notices)


@pytest.mark.parametrize(
    'table,column,field',
    [
        ('Characters', 'CharacterID', 'character_id'),
        ('Profiles', 'BuildProfileID', 'profile_id'),
        ('Branches', 'ComparisonBranchID', 'branch_id'),
        ('Arks', 'ArkID', 'ark_id'),
    ],
)
def test_each_absent_comparison_identity_is_inactive_not_lost(
    tmp_path, table, column, field
):
    _, catalog, future, current, known, vm = comparison_fixture(tmp_path)
    without = deepcopy(catalog)
    without[table] = [r for r in without[table] if r[column] != future['state'][field]]
    store = S.ComparisonStore(tmp_path, without, '2D4 missing one ID').load()
    assert future in store.held_records and future not in store.records
    store.save()
    assert future in json.loads(store.path.read_bytes())['records']
    assert future in S.ComparisonStore(tmp_path, catalog, 'restored').load().records


def test_unknown_inventory_id_does_not_allow_invalid_stat_or_structure(tmp_path):
    c = load_extended_catalog()
    raw = json.loads((F / '03_ark.json').read_bytes())['records'][0]
    raw['ark_id']['value'] = 'SYNTHETIC_FUTURE_ARK'
    raw['id'] = 'invalid id with spaces'
    raw = S.seal(raw)
    with pytest.raises(I.InventoryError):
        I.validate_record(raw, catalog=c, _own_unknown_ids=True)
