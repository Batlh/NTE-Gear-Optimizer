"""T-M01: one full validation after a stamp change, raw records unchanged."""

from copy import deepcopy
import json
from pathlib import Path
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app import inventory_codec as I
from nte_gear_optimizer_app import comparison_storage as S
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog


def test_foreign_stamp_cache_persists_without_adopting_records(tmp_path, monkeypatch):
    current = load_extended_catalog()
    older = deepcopy(current)
    older['PayloadSHA256'] = 'C' * 64
    raw = json.loads(
        (
            Path(__file__).parent
            / 'fixtures/inventory_2c2/inventory_examples/01_module.json'
        ).read_bytes()
    )['records'][0]
    raw['data_stamp'] = S.data_stamp(older)
    raw = S.seal(raw)
    store = InventoryStore(tmp_path, older, 'old')
    store.commit(records=[raw])
    before = json.loads(store.path.read_bytes())
    old_page = (
        store.directory / 'commits' / before['commit_id'] / 'part_000001.json'
    ).read_bytes()
    original = I.validate_record
    calls = []

    def counted(*a, **kw):
        calls.append(1)
        return original(*a, **kw)

    monkeypatch.setattr(I, 'validate_record', counted)
    for _ in range(3):
        again = InventoryStore(tmp_path, current, 'new').load()
        assert again.records == [raw] and again.different_stamp_count() == 1
    assert len(calls) == 1
    after = json.loads(store.path.read_bytes())
    new_page = (
        store.directory / 'commits' / after['commit_id'] / 'part_000001.json'
    ).read_bytes()
    assert old_page == new_page and before['commit_id'] != after['commit_id']
    assert store.path.with_suffix('.json.bak').exists()
