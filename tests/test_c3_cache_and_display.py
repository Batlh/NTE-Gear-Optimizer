"""Cache promotion preserves every page byte; decimal display changes no input."""

import hashlib
import json
from pathlib import Path
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.inventory_canonical import canonical, display_number
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog


def test_legacy_full_load_promotes_cache_without_payload_change(tmp_path, monkeypatch):
    catalog = load_extended_catalog()
    store = InventoryStore(tmp_path, catalog, '2C3')
    payload = (
        Path(__file__).parent
        / 'fixtures/inventory_2c2/inventory_examples/01_module.json'
    ).read_bytes()
    store.apply_import(store.plan_import(payload), {})
    pointer = json.loads(store.path.read_bytes())
    old_dir = store.directory / 'commits' / pointer['commit_id']
    meta = json.loads((old_dir / 'metadata.json').read_bytes())
    meta.pop('validated')
    raw = canonical(meta)
    (old_dir / 'metadata.json').write_bytes(raw)
    pointer['metadata_sha256'] = hashlib.sha256(raw).hexdigest()
    original_pointer = canonical(pointer)
    store.path.write_bytes(original_pointer)
    loaded = InventoryStore(tmp_path, catalog, '2C3').load()
    new_pointer = json.loads(store.path.read_bytes())
    new_dir = store.directory / 'commits' / new_pointer['commit_id']
    assert old_dir != new_dir
    assert store.path.with_suffix('.json.bak').read_bytes() == original_pointer
    assert (old_dir / 'part_000001.json').read_bytes() == (
        new_dir / 'part_000001.json'
    ).read_bytes()
    assert loaded.records == store.records
    assert 'validated' in json.loads((new_dir / 'metadata.json').read_bytes())

    def forbidden(*args, **kwargs):
        raise AssertionError('second restart must use verified cache')

    monkeypatch.setattr(InventoryStore, '_validate_group', forbidden)
    assert InventoryStore(tmp_path, catalog, '2C3').load().records == store.records


def test_decimal_display_leaves_identifiers_and_canonical_input_alone():
    assert display_number('37.5') == '37,5'
    assert display_number('ARK_1.5') == 'ARK_1.5'
    assert display_number(80) == '80'
    assert canonical({'value': '37.5'}) == b'{"value":"37.5"}'


def test_legacy_normalization_is_not_lost_on_next_restart(tmp_path):
    catalog = load_extended_catalog()
    store = InventoryStore(tmp_path, catalog, '2C3')
    payload = (
        Path(__file__).parent
        / 'fixtures/inventory_2c2/inventory_examples/01_module.json'
    ).read_bytes()
    store.apply_import(store.plan_import(payload), {})
    pointer = json.loads(store.path.read_bytes())
    directory = store.directory / 'commits' / pointer['commit_id']
    page = directory / 'part_000001.json'
    doc = json.loads(page.read_bytes())
    doc['records'][0]['checksum'] = '0' * 64
    changed = canonical(doc)
    page.write_bytes(changed)
    meta = json.loads((directory / 'metadata.json').read_bytes())
    meta.pop('validated')
    meta['pages'][0]['sha256'] = hashlib.sha256(changed).hexdigest()
    raw = canonical(meta)
    (directory / 'metadata.json').write_bytes(raw)
    pointer['metadata_sha256'] = hashlib.sha256(raw).hexdigest()
    store.path.write_bytes(canonical(pointer))
    first = InventoryStore(tmp_path, catalog, '2C3').load()
    assert first.records[0]['modified'] is True
    second = InventoryStore(tmp_path, catalog, '2C3').load()
    assert second.records == first.records
    assert json.loads(store.path.read_bytes())['commit_id'] == pointer['commit_id']
