"""2C-2 boundary regressions: no UI or calculation changes."""

from copy import deepcopy
import json

import pytest
from nte_gear_optimizer_app import comparison_storage as S
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
from nte_gear_optimizer_app.viewmodel import ComparisonViewModel


@pytest.fixture
def vm():
    model = ComparisonViewModel(load_extended_catalog())
    model.choose_character(model.catalog['Characters'][0]['CharacterID'])
    return model


def test_real_format2_migration_preserves_checksum_semantics_and_foreign_stamp(
    tmp_path, vm
):
    record = S.make_record(vm, 'Änderung – ü ß 🥝', S.data_stamp(vm.catalog))
    record['format_version'] = 2
    record['data_stamp']['package_id'] = 'OLDER'
    record = S.seal(record)
    doc = {
        'format_version': 2,
        'app_version': '2C-1',
        'data_stamp': record['data_stamp'],
        'records': [record],
        'current': record,
    }
    store = S.ComparisonStore(tmp_path, vm.catalog, '2C-2')
    store.path.write_bytes(S.canonical(doc))
    store.load()
    assert store.current['modified'] is False
    assert store.records[0]['format_version'] == 3
    assert store.current['data_stamp'] == record['data_stamp']
    store.save()
    migrated = json.loads(store.path.read_bytes())
    assert migrated['content_type'] == 'NTE_COMPARISONS'
    assert migrated['format_version'] == 3
    imported = S.import_records(S.canonical(doc), vm.catalog)
    assert imported['records'][0]['modified'] is False
    assert imported['records'][0]['state'] == record['state']


def test_edit_does_not_adopt_stamp_or_conflate_tamper_flag(tmp_path, vm):
    store = S.ComparisonStore(tmp_path, vm.catalog, '2C-2')
    record = S.make_record(vm, 'alt', S.data_stamp(vm.catalog))
    record['data_stamp']['package_id'] = 'OLDER'
    record['modified'] = True
    store.current = S.seal(record)
    vm.current['ScaleDirect'] = '123'
    store.save_current(vm, edited=True)
    assert store.current['modified'] is False
    assert store.current['data_stamp'] == record['data_stamp']
    named = store.save_named(vm, 'Kopie', edited=True)
    assert named['data_stamp'] == record['data_stamp']
    with pytest.raises(S.StorageError, match='bestätigen'):
        store.adopt_current_data_stamp()
    before_state = deepcopy(store.current['state'])
    store.adopt_current_data_stamp(confirmed=True)
    assert store.current['data_stamp'] == S.data_stamp(vm.catalog)
    assert store.current['state'] == before_state
    assert named['data_stamp'] == record['data_stamp']


@pytest.mark.parametrize(
    'version,kind', [(3, None), (3, 'NTE_INVENTORY'), (1, 'NTE_INVENTORY')]
)
def test_file_kind_rejected_before_records(vm, version, kind):
    doc = S.envelope([], S.data_stamp(vm.catalog), 'test')
    doc['format_version'] = version
    if kind is None:
        doc.pop('content_type')
    else:
        doc['content_type'] = kind
    with pytest.raises(S.StorageError, match='Dateiart'):
        S.decode(S.canonical(doc))


def test_summary_names_outcome_and_reason_for_each_record(vm):
    good = S.make_record(vm, 'richtig', S.data_stamp(vm.catalog))
    marked = S.make_record(vm, 'verändert', S.data_stamp(vm.catalog))
    marked['checksum'] = '0' * 64
    bad = {'name': 'abgelehnt'}
    result = S.import_records(
        S.canonical(S.envelope([good, marked, bad], S.data_stamp(vm.catalog), 'test')),
        vm.catalog,
    )
    assert [(r['name'], r['result']) for r in result['summary']] == [
        ('richtig', 'übernommen'),
        ('verändert', 'markiert'),
        ('abgelehnt', 'abgewiesen'),
    ]
    assert all(r['reason'] for r in result['summary'])
