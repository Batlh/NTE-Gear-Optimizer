"""Referenced-build cache boundary; synthetic records only."""

from pathlib import Path
import json, random
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog


def test_unreferenced_changes_skip_validation(tmp_path, monkeypatch):
    records = json.loads(
        (
            Path(__file__).parent
            / 'fixtures/inventory_2c2/inventory_examples/01_module.json'
        ).read_bytes()
    )['records']
    catalog = load_extended_catalog()
    s = InventoryStore(tmp_path, catalog, 'TEST')
    s.commit(records=records)

    def forbidden(*args, **kwargs):
        raise AssertionError('unreferenced build invalidated cache')

    monkeypatch.setattr(InventoryStore, '_validate_group', forbidden)
    for ids in [[], ['synthetic-one'], ['synthetic-two'], []]:
        assert (
            InventoryStore(tmp_path, catalog, 'TEST', build_ids=ids).load().records
            == s.records
        )


def test_seeded_reference_changes_match_full_validation(tmp_path):
    records = json.loads(
        (
            Path(__file__).parent
            / 'fixtures/inventory_2c2/inventory_examples/05_equipped_and_planned.json'
        ).read_bytes()
    )['records']
    catalog = load_extended_catalog()
    s = InventoryStore(tmp_path, catalog, 'TEST', build_ids=['synthetic-build-1'])
    s.commit(records=records)
    rng = random.Random(20270101)
    for _ in range(200):
        ids = {f'synthetic-other-{rng.randrange(10)}'}
        if rng.randrange(2):
            ids.add('synthetic-build-1')
        loader = InventoryStore(tmp_path, catalog, 'TEST', build_ids=ids)
        cached, _ = loader._generation(loader.path)
        full, _ = loader._generation(loader.path, force_full=True)
        assert cached == full
        loader.load()


def test_changed_schema_or_catalog_stamp_requires_full_validation(
    tmp_path, monkeypatch
):
    from copy import deepcopy
    from nte_gear_optimizer_app import inventory_codec as I

    records = json.loads(
        (
            Path(__file__).parent
            / 'fixtures/inventory_2c2/inventory_examples/01_module.json'
        ).read_bytes()
    )['records']
    catalog = load_extended_catalog()
    store = InventoryStore(tmp_path, catalog, 'SYNTHETIC')
    store.commit(records=records)
    original = InventoryStore._validate_group
    calls = []

    def counted(self, *args, **kwargs):
        calls.append(True)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(InventoryStore, '_validate_group', counted)
    other = deepcopy(catalog)
    other['PayloadSHA256'] = 'C' * 64
    loaded = InventoryStore(tmp_path, other, 'SYNTHETIC').load()
    assert calls and len(loaded.all_records()) == len(records)
    InventoryStore(tmp_path, catalog, 'SYNTHETIC').load()
    calls.clear()
    contract = deepcopy(I.contract())
    contract['title'] = 'Synthetic schema revision; no validation rule changed'
    monkeypatch.setattr(I, 'contract', lambda: contract)
    # Catalog is unchanged here: only the schema hash differs from the refreshed marker.
    loaded = InventoryStore(tmp_path, catalog, 'SYNTHETIC').load()
    assert calls and len(loaded.all_records()) == len(records)


def test_metadata_and_pointer_tampering_never_enter_fast_path(tmp_path):
    import pytest
    from nte_gear_optimizer_app import inventory_codec as I

    records = json.loads(
        (
            Path(__file__).parent
            / 'fixtures/inventory_2c2/inventory_examples/01_module.json'
        ).read_bytes()
    )['records']
    catalog = load_extended_catalog()
    store = InventoryStore(tmp_path, catalog, 'SYNTHETIC')
    store.commit(records=records)
    pointer = json.loads(store.path.read_bytes())
    meta = store.directory / 'commits' / pointer['commit_id'] / 'metadata.json'
    meta.write_bytes(meta.read_bytes() + b' ')
    with pytest.raises(I.InventoryError):
        store._generation(store.path)
    # Preserve the damaged metadata evidence; an invalid pointer must also be rejected.
    pointer['commit_id'] = 'invalid-generation'
    store.path.write_text(json.dumps(pointer), encoding='utf-8', newline='\n')
    with pytest.raises(I.InventoryError):
        store._generation(store.path)


def test_actual_unreferenced_comparison_operations_do_not_revalidate_inventory(
    tmp_path, monkeypatch
):
    from nte_gear_optimizer_app import comparison_storage as S
    from nte_gear_optimizer_app.viewmodel import ComparisonViewModel

    catalog = load_extended_catalog()
    vm = ComparisonViewModel(catalog)
    vm.choose_character('AKANE')
    comparisons = S.ComparisonStore(
        tmp_path / 'comparisons', catalog, 'SYNTHETIC'
    ).load()
    records = json.loads(
        (
            Path(__file__).parent
            / 'fixtures/inventory_2c2/inventory_examples/01_module.json'
        ).read_bytes()
    )['records']
    inventory = InventoryStore(tmp_path / 'inventory', catalog, 'SYNTHETIC')
    inventory.commit(records=records)

    def forbidden(*args, **kwargs):
        raise AssertionError('unreferenced comparison operation discarded marker')

    monkeypatch.setattr(InventoryStore, '_validate_group', forbidden)

    def reload():
        loaded = InventoryStore(
            tmp_path / 'inventory',
            catalog,
            'SYNTHETIC',
            build_ids=[r['id'] for r in comparisons.records],
        ).load()
        assert loaded.records == inventory.records

    first = comparisons.save_named(vm, 'Synthetic first')
    reload()
    comparisons.rename(first['id'], 'Synthetic renamed')
    reload()
    imported = S.make_record(vm, 'Synthetic imported', S.data_stamp(catalog))
    result = comparisons.import_file(
        S.canonical(S.envelope([imported], S.data_stamp(catalog), 'SYNTHETIC'))
    )
    assert len(result['records']) == 1 and not result['rejected'], result
    accepted = result['records'][0]
    assert accepted in comparisons.records
    assert (
        accepted['name'] == imported['name']
        and accepted['state'] == imported['state']
        and accepted['data_stamp'] == imported['data_stamp']
    )
    reload()
    comparisons.delete(first['id'])
    reload()
