"""Patch1.6 source and stamp-only adoption; pure Python, no UI."""

from copy import deepcopy
from pathlib import Path
import hashlib, json, importlib.util
import pytest
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.inventory_adapter import adapt_piece, reference_status
from nte_gear_optimizer_app.numeric_domains import NUMERIC_FIELDS
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
from nte_gear_optimizer_app.console_presentation import ConsolePresentation
from nte_gear_optimizer_app import console_plans as C
from nte_gear_optimizer_app.inventory_draft import fact
from nte_gear_optimizer_app.inventory_canonical import seal

R = Path(__file__).parents[1]


def imported():
    p = R / 'tools/import_patch16.py'
    spec = importlib.util.spec_from_file_location('patch16_importer', p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_source_reproduction_counts_and_base_unchanged():
    m = imported()
    package = R / 'data/patch_1_6_r1'
    first = m.convert(package / 'source', package / 'base_catalog_2d2.json')
    second = m.convert(package / 'source', package / 'base_catalog_2d2.json')
    assert tuple(map(m.serialize, first)) == tuple(map(m.serialize, second))
    assert m.serialize(first[0]) == (package / 'payload.json').read_bytes()
    assert m.serialize(first[1]) == (R / 'tests/fixtures/catalog_2d3.json').read_bytes()
    assert first[2] == {
        'targets': 192,
        'profiles': 32,
        'characters': 27,
        'branches': 74,
        'existing_same_minimum': 108,
        'new_targets': 84,
    }


def setup_inventory(tmp_path):
    old = json.loads((R / 'data/patch_1_6_r1/base_catalog_2d2.json').read_bytes())
    record = json.loads(
        (
            R / 'tests/fixtures/inventory_2c2/inventory_examples/01_module.json'
        ).read_bytes()
    )['records'][0]
    record['native_shape_id']['value'] = 'SHAPE_VERTICAL_2'
    record = seal(record)
    original = InventoryStore(tmp_path, old, 'synthetic-old')
    original.commit(records=[record], archived={record['id']})
    return record, InventoryStore(
        tmp_path, load_extended_catalog(), 'synthetic-current'
    )


def hashes(root):
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in root.rglob('*')
        if p.is_file()
    }


def test_legacy_open_byte_equal_and_atomic_stamp_receipts_survive_restart(tmp_path):
    record, store = setup_inventory(tmp_path)
    before = hashes(tmp_path)
    original_pointer = store.path.read_bytes()
    old_pointer = json.loads(original_pointer)
    old_directory = store.directory / 'commits' / old_pointer['commit_id']
    old_page = (old_directory / 'part_000001.json').read_bytes()
    store.load()
    # 2D-4 T-M01 deliberately adds derived cache metadata after a stamp change.
    # Every old generation byte and every user payload byte must stay intact.
    after = hashes(tmp_path)
    assert all(
        after.get(name) == digest
        for name, digest in before.items()
        if name != 'inventory/inventory.json'
    )
    new_pointer = json.loads(store.path.read_bytes())
    assert (
        store.directory / 'commits' / new_pointer['commit_id'] / 'part_000001.json'
    ).read_bytes() == old_page
    assert store.path.with_suffix('.json.bak').read_bytes() == original_pointer
    cached = hashes(tmp_path)
    InventoryStore(tmp_path, load_extended_catalog(), 'synthetic-current').load()
    assert hashes(tmp_path) == cached
    old = deepcopy(store.records[0])
    plan = C.new_plan('AKANE')
    assert C.set_piece(plan, old, 2, 1) is None
    result = adapt_piece(
        old, {'ScalingStat': 'ANG'}, input_fields=NUMERIC_FIELDS, slot='x'
    )
    assert store.adopt_all_data_stamps(confirmed=True) == 1
    changed = store.records[0]
    assert {k for k in old if old[k] != changed[k]} <= {
        'data_stamp',
        'updated_utc',
        'checksum',
    }
    assert store.archived == {old['id']}
    reopened = InventoryStore(
        tmp_path, load_extended_catalog(), 'synthetic-current'
    ).load()
    assert reopened.checksum_matches(old['checksum'], reopened.records[0])
    assert (
        reference_status(
            result['reference'],
            reopened.records,
            set(),
            result['inputs'],
            checksum_matches=reopened.checksum_matches,
        )
        == 'Inventar-Schnappschuss unverändert'
    )
    view = ConsolePresentation().summary(
        plan, reopened.records, set(), checksum_matches=reopened.checksum_matches
    )
    assert not any(n['status'].startswith('Werte geändert') for n in view['notes'])
    before = hashes(tmp_path)
    assert reopened.adopt_all_data_stamps(confirmed=True) == 0
    assert hashes(tmp_path) == before


def test_adoption_failure_keeps_pointer_records_and_receipts(tmp_path, monkeypatch):
    from nte_gear_optimizer_app import inventory_store as module

    record, store = setup_inventory(tmp_path)
    store.load()
    pointer = store.path.read_bytes()
    old = deepcopy(store.records)
    write = module.atomic_write

    def fail(path, payload):
        if path == store.path:
            raise OSError('synthetic pointer failure')
        return write(path, payload)

    monkeypatch.setattr(module, 'atomic_write', fail)
    with pytest.raises(OSError):
        store.adopt_all_data_stamps(confirmed=True)
    assert (
        store.path.read_bytes() == pointer
        and store.records == old
        and store._stamp_equivalents == {}
    )


def test_real_value_edit_is_not_stamp_equivalent(tmp_path):
    record, store = setup_inventory(tmp_path)
    store.load()
    store.adopt_all_data_stamps(confirmed=True)
    edited = deepcopy(store.records[0])
    edited['main_stats']['STAT_ATK']['value']['value'] = '999'
    edited = seal(edited)
    assert not store.checksum_matches(record['checksum'], edited)
