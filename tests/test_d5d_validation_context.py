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
