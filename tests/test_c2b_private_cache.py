"""Private raw-byte cache boundary; imports/recovery stay fully validated."""

from copy import deepcopy
import json
from pathlib import Path
import pytest
from nte_gear_optimizer_app import inventory_codec as I
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.inventory_canonical import seal
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog


@pytest.fixture
def prepared(tmp_path):
    catalog = load_extended_catalog()
    row = json.loads(
        (
            Path(__file__).parent
            / 'fixtures/inventory_2c2/inventory_examples/01_module.json'
        ).read_bytes()
    )['records'][0]
    s = InventoryStore(tmp_path, catalog, '2C2B')
    s.put(row)
    return s, catalog, row


def test_hash_verified_own_restart_skips_per_record_validation(prepared, monkeypatch):
    s, catalog, row = prepared

    def forbidden(*args, **kwargs):
        raise AssertionError('full validation in trusted own restart')

    monkeypatch.setattr(InventoryStore, '_validate_group', forbidden)
    monkeypatch.setattr(I, 'decode', forbidden)
    monkeypatch.setattr(I, 'validate_record', forbidden)
    loaded = InventoryStore(s.directory.parent, catalog, '2C2B').load()
    assert loaded.records == s.records
    assert loaded.diagnostics == s.diagnostics


def test_import_still_validates_and_rejects_bad_record(prepared):
    s, catalog, row = prepared
    bad = deepcopy(row)
    bad['id'] = 'not-a-uuid'
    bad = seal(bad)
    payload = I.canonical(
        I.envelope(
            [bad],
            I.data_stamp(catalog) if hasattr(I, 'data_stamp') else row['data_stamp'],
            'test',
        )
    )
    result = s.plan_import(payload)
    assert result['rejected'] and not result['additions']


def test_page_hash_deviation_diagnoses_and_restores_fully_checked_backup(
    prepared, monkeypatch
):
    s, catalog, row = prepared
    s.archive(row['id'])
    pointer = json.loads(s.path.read_bytes())
    directory = s.directory / 'commits' / pointer['commit_id']
    page = directory / 'part_000001.json'
    page.write_bytes(page.read_bytes() + b' ')
    original = InventoryStore._validate_group
    calls = []

    def check(self, *args, **kwargs):
        calls.append(True)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(InventoryStore, '_validate_group', check)
    loaded = InventoryStore(s.directory.parent, catalog, '2C2B').load()
    assert calls and loaded.records[0]['id'] == row['id']
    assert any('Sicherung geladen' in n for n in loaded.notices)
    assert page.read_bytes().endswith(b' ')  # damaged evidence is retained


def test_context_change_runs_full_validation(prepared, monkeypatch):
    s, catalog, row = prepared
    # Phase2D-5d: only an actually referenced build affects validation.
    fixture = json.loads(
        (
            Path(__file__).parent
            / 'fixtures/inventory_2c2/inventory_examples/05_equipped_and_planned.json'
        ).read_bytes()
    )
    s.build_ids = {'synthetic-build-1'}
    s.commit(records=fixture['records'])
    calls = []
    original = InventoryStore._validate_group

    def check(self, *args, **kwargs):
        calls.append(True)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(InventoryStore, '_validate_group', check)
    loaded = InventoryStore(
        s.directory.parent, catalog, '2C2B', build_ids=['new-reference']
    ).load()
    assert calls
    assert len(loaded.deferred) == 1
    assert loaded.deferred[0]['record']['build_id']['value'] == 'synthetic-build-1'


def test_legacy_generation_still_loads_full(prepared, monkeypatch):
    s, catalog, row = prepared
    pointer = json.loads(s.path.read_bytes())
    directory = s.directory / 'commits' / pointer['commit_id']
    meta = json.loads((directory / 'metadata.json').read_bytes())
    meta.pop('validated')
    import hashlib

    raw = I.canonical(meta)
    (directory / 'metadata.json').write_bytes(raw)
    pointer['metadata_sha256'] = hashlib.sha256(raw).hexdigest()
    s.path.write_bytes(I.canonical(pointer))
    calls = []
    original = InventoryStore._validate_group

    def check(self, *args, **kwargs):
        calls.append(True)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(InventoryStore, '_validate_group', check)
    assert (
        InventoryStore(s.directory.parent, catalog, '2C2B').load().records == s.records
    )
    assert calls
