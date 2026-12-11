"""Private persistence, conflict decisions, archive and crash boundaries."""

from copy import deepcopy
import json
from pathlib import Path

import pytest
from nte_gear_optimizer_app import inventory_codec as I
from nte_gear_optimizer_app import inventory_store as M
from nte_gear_optimizer_app.comparison_storage import canonical, seal, data_stamp
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog

FIXTURES = Path(__file__).parent / 'fixtures/inventory_2c2'


@pytest.fixture
def catalog():
    return load_extended_catalog()


@pytest.fixture
def record():
    return json.loads((FIXTURES / 'inventory_examples/01_module.json').read_bytes())[
        'records'
    ][0]


def store(tmp_path, catalog):
    return M.InventoryStore(tmp_path, catalog, '2C-2')


def test_restart_archive_restore_delete_snapshot_boundary(tmp_path, catalog, record):
    s = store(tmp_path, catalog)
    s.put(record)
    identifier = record['id']
    assert store(tmp_path, catalog).load().records[0]['id'] == identifier
    s.archive(identifier)
    r = store(tmp_path, catalog).load()
    assert identifier in r.archived and r.records[0]['id'] == identifier
    assert json.loads(r.export()[0])['records'] == []
    r.restore(identifier)
    assert identifier not in r.archived and r.records[0]['id'] == identifier
    with pytest.raises(I.InventoryError, match='bestätigen'):
        r.hard_delete(identifier, confirmed=True, references=['comparison-x'])
    r.hard_delete(
        identifier,
        confirmed=True,
        references=['comparison-x'],
        acknowledged_refs=['comparison-x'],
    )
    assert not r.records and identifier in r.archived
    # No store API is given a comparison state to mutate; snapshot stays owned
    # by the comparison adapter, not by archive or hard-delete operations.


def test_atomic_pointer_failure_keeps_previous_generation(
    tmp_path, catalog, record, monkeypatch
):
    s = store(tmp_path, catalog)
    s.put(record)
    previous = s.path.read_bytes()
    original = M.atomic_write

    def fail(path, payload):
        if path == s.path:
            raise OSError('simulated pointer commit failure')
        original(path, payload)

    monkeypatch.setattr(M, 'atomic_write', fail)
    changed = deepcopy(record)
    changed['main_stats']['STAT_ATK']['value']['value'] = '85'
    with pytest.raises(OSError):
        s.put(changed, edited=True)
    assert s.path.read_bytes() == previous
    loaded = store(tmp_path, catalog).load()
    assert loaded.records[0]['main_stats']['STAT_ATK']['value']['value'] == '84'
    assert len(list((s.directory / 'commits').iterdir())) == 2


def test_corrupt_pointer_uses_backup_and_preserves_original(tmp_path, catalog, record):
    s = store(tmp_path, catalog)
    s.put(record)
    s.archive(record['id'])
    s.path.write_bytes(b'bad JSON')
    loaded = store(tmp_path, catalog).load()
    assert loaded.records
    assert any('Sicherung geladen' in n for n in loaded.notices)
    assert (
        list(s.directory.glob('inventory.corrupt.*.json'))[0].read_bytes()
        == b'bad JSON'
    )


def test_foreign_future_private_format_is_never_overwritten(tmp_path, catalog):
    s = store(tmp_path, catalog)
    s.path.parent.mkdir(parents=True)
    s.path.write_bytes(canonical({'storage_version': 999}))
    before = s.path.read_bytes()
    s.load()
    with pytest.raises(I.InventoryError):
        s.commit()
    assert s.path.read_bytes() == before


@pytest.mark.parametrize('choice', ['replace', 'copy', 'skip'])
def test_conflict_requires_explicit_choice_per_piece(tmp_path, catalog, record, choice):
    s = store(tmp_path, catalog)
    s.put(record)
    changed = deepcopy(s.records[0])
    changed['main_stats']['STAT_ATK']['value']['value'] = '85'
    changed = seal(changed)
    payload = canonical(I.envelope([changed], data_stamp(catalog), 'test'))
    plan = s.plan_import(payload)
    assert len(plan['conflicts']) == 1
    before = s.path.read_bytes()
    with pytest.raises(I.InventoryError, match='ausdrücklich'):
        s.apply_import(plan, {})
    assert s.path.read_bytes() == before
    s.apply_import(plan, {record['id']: choice})
    assert len(s.records) == (2 if choice == 'copy' else 1)
    if choice == 'replace':
        assert s.records[0]['main_stats']['STAT_ATK']['value']['value'] == '85'
    if choice == 'skip':
        assert s.records[0]['main_stats']['STAT_ATK']['value']['value'] == '84'
    if choice == 'copy':
        assert len({r['id'] for r in s.records}) == 2


def test_timestamp_alone_is_not_different_physical_piece(tmp_path, catalog, record):
    s = store(tmp_path, catalog)
    s.put(record)
    same = deepcopy(s.records[0])
    same['updated_utc'] = '2026-12-10T00:00:00+00:00'
    payload = canonical(I.envelope([seal(same)], data_stamp(catalog), 'test'))
    plan = s.plan_import(payload)
    assert not plan['conflicts'] and not plan['additions']
    assert plan['summary'][0]['result'] == 'übersprungen'


def test_edit_preserves_old_stamp_independently_of_modified(tmp_path, catalog, record):
    record['data_stamp']['package_id'] = 'NTE_PATCH_1.4'
    record['modified'] = True
    s = store(tmp_path, catalog)
    s.put(seal(record))
    changed = deepcopy(s.records[0])
    changed['enhancement_level']['value'] = 19
    s.put(changed, edited=True)
    assert s.records[0]['data_stamp']['package_id'] == 'NTE_PATCH_1.4'
    assert not s.records[0]['modified']


def test_two_thousand_and_one_records_are_not_truncated_on_disk(
    tmp_path, catalog, record
):
    rows = []
    for i in range(2001):
        r = deepcopy(record)
        r['id'] = f'00000000-0000-4000-8000-{i:012d}'
        rows.append(seal(r))
    s = store(tmp_path, catalog)
    s.commit(records=rows)
    pointer = json.loads(s.path.read_bytes())
    meta = json.loads(
        (s.directory / 'commits' / pointer['commit_id'] / 'metadata.json').read_bytes()
    )
    assert len(meta['pages']) == 2
    r = store(tmp_path, catalog).load()
    assert len(r.records) == 2001
    assert {v['id'] for v in r.records} == {v['id'] for v in rows}
