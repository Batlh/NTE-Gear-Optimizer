"""Cases from accepted Review decision D304215B..., no new domain values."""

from copy import deepcopy
import json
from pathlib import Path
import pytest
from nte_gear_optimizer_app import comparison_storage as S
from nte_gear_optimizer_app import inventory_codec as I
from nte_gear_optimizer_app.inventory_canonical import canonical
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.viewmodel import ComparisonViewModel
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog

FIXTURES = Path(__file__).parent / 'fixtures/inventory_2c2/inventory_examples'


@pytest.fixture
def vm():
    value = ComparisonViewModel(load_extended_catalog())
    # Empty numeric maps are valid unknown input, not fabricated zeros; keep1000
    # valid empty comparisons under the separate5MiB aggregate budget.
    value.current = {}
    value.item_x = {}
    value.item_y = {}
    return value


def record(vm, name):
    return S.make_record(vm, name, S.data_stamp(vm.catalog))


def test_q1_comparison_file_limits(vm):
    with pytest.raises(S.StorageError):
        S.decode(b'x' * (S.MAX_BYTES + 1))
    doc = S.envelope([record(vm, 'A')] * 1001, S.data_stamp(vm.catalog), 'same')
    with pytest.raises(S.StorageError):
        S.decode(S.canonical(doc))
    with pytest.raises(S.StorageError, match='JSON zu tief verschachtelt'):
        S.decode(('[' * 21 + '0' + ']' * 21).encode())


@pytest.mark.parametrize('before,accepted', [(999, False), (998, True)])
def test_q1_comparison_aggregate_count_atomic(tmp_path, vm, before, accepted):
    store = S.ComparisonStore(tmp_path, vm.catalog, 'same')
    store.records = [record(vm, 'Alt' + str(i)) for i in range(before)]
    store.save()
    payload = S.canonical(
        S.envelope(
            [record(vm, 'Neu1'), record(vm, 'Neu2')], S.data_stamp(vm.catalog), 'same'
        )
    )
    old = store.path.read_bytes()
    if accepted:
        store.import_file(payload)
        assert len(store.records) == 1000
    else:
        with pytest.raises(S.StorageError, match='1000'):
            store.import_file(payload)
        assert store.path.read_bytes() == old and len(store.records) == 999


def test_q1_aggregate_bytes_does_not_promote_partial_state(tmp_path, vm):
    store = S.ComparisonStore(tmp_path, vm.catalog, 'same')
    store.save_current(vm)
    old = store.path.read_bytes()
    old_current = deepcopy(store.current)
    vm.current['ScaleDirect'] = '?' * S.MAX_BYTES
    with pytest.raises(S.StorageError, match='5 MB'):
        store.save_current(vm, edited=True)
    assert store.path.read_bytes() == old and store.current == old_current


def test_q1_inventory_exact_limits(vm):
    with pytest.raises(I.InventoryError, match='INV-E03'):
        I.decode(b'x' * (I.MAX_BYTES + 1))
    example = json.loads((FIXTURES / '01_module.json').read_bytes())
    example['records'] *= 2001
    with pytest.raises(I.InventoryError, match='INV-E03'):
        I.decode(canonical(example))
    doc = json.loads((FIXTURES / 'size_max_MODULE.json').read_bytes())
    r = doc.get('records', [doc])[0]
    assert len(canonical(r)) == 8192
    r['checksum'] += '0'
    assert len(canonical(r)) == 8193
    with pytest.raises(I.InventoryError, match='INV-E04'):
        I.validate_record(r, catalog=vm.catalog)
    doc = json.loads((FIXTURES / 'size_max_HEADER.json').read_bytes())
    doc['size_padding'] += 'x'
    assert len(canonical({**doc, 'records': []})) == 4097
    with pytest.raises(I.InventoryError, match='INV-E05'):
        I.decode(canonical(doc))


def test_q2_comparison_repeat_is_new_copy_and_suffix_bounded(tmp_path, vm):
    store = S.ComparisonStore(tmp_path, vm.catalog, 'same')
    original = record(vm, 'Ä' * 40)
    payload = S.canonical(S.envelope([original], S.data_stamp(vm.catalog), 'same'))
    store.import_file(payload)
    store.import_file(payload)
    one, two = store.records
    assert one['id'] != two['id'] != original['id']
    assert (
        one['name'] == 'Ä' * 40
        and two['name'].endswith(' (2)')
        and len(two['name']) == 40
    )
    for key in ('state', 'data_stamp', 'modified', 'updated_utc', 'format_version'):
        assert one[key] == two[key] == original[key]
    native = S.ComparisonStore(tmp_path / 'roundtrip', vm.catalog, 'same')
    native.import_file(store.export())
    for a, b in zip(store.records, native.records, strict=True):
        for key in ('state', 'data_stamp', 'modified', 'updated_utc', 'format_version'):
            assert a[key] == b[key]
    bad = deepcopy(original)
    bad['checksum'] = '0' * 64
    result = S.import_records(
        S.canonical(S.envelope([bad], S.data_stamp(vm.catalog), 'same')), vm.catalog
    )
    assert result['summary'][0]['result'] == 'markiert'


def test_q1_inventory_2001_split_roundtrip_no_total_cap(tmp_path, vm):
    sample = json.loads((FIXTURES / '01_module.json').read_bytes())['records'][0]
    records = [
        {**sample, 'id': f'00000000-0000-4000-8000-{i:012d}'} for i in range(2001)
    ]
    from nte_gear_optimizer_app.inventory_canonical import seal

    records = [seal(row) for row in records]
    files = I.export_chunks(records, S.data_stamp(vm.catalog), 'same')
    assert [len(json.loads(p)['records']) for p in files] == [2000, 1]
    other = InventoryStore(tmp_path, vm.catalog, 'same')
    for payload in files:
        other.apply_import(other.plan_import(payload), {})
    assert {r['id'] for r in other.records} == {r['id'] for r in records}
    assert {r['id']: r for r in other.records} == {r['id']: r for r in records}
