"""Frozen Research examples and independent boundary mutations."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pytest
from nte_gear_optimizer_app import inventory_codec as I
from nte_gear_optimizer_app.comparison_storage import (
    canonical,
    checksum,
    seal,
    data_stamp,
)
from nte_gear_optimizer_app.inventory_schema import validate, SchemaError
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog

FIXTURES = Path(__file__).parent / 'fixtures/inventory_2c2'
CASES = json.loads(
    (FIXTURES / 'inventory_examples/expectations.json').read_text(encoding='utf-8')
)
VECTORS = json.loads((FIXTURES / 'CANONICAL_VECTORS.json').read_text(encoding='utf-8'))[
    'vectors'
]


@pytest.fixture(scope='module')
def catalog():
    return load_extended_catalog()


@pytest.mark.parametrize('case', CASES, ids=lambda c: c['file'])
def test_frozen_research_example(case, catalog):
    payload = (FIXTURES / case['file']).read_bytes()
    result = I.validate_file(
        payload, catalog=catalog, build_ids=('synthetic-build-1', 'synthetic-build-2')
    )
    codes = {r['code'] for r in result['rejected'] + result['deferred']}
    codes.update(
        w['code'] for warnings in result['diagnostics'].values() for w in warnings
    )
    if case['diagnostic']:
        assert case['diagnostic'] in codes, result
    if case['expected'].startswith('ANNEHMEN'):
        assert not result['rejected'] and not result['deferred'], result
        assert result['records']
    if 'MARKIERT' in case['expected']:
        assert any(r['modified'] for r in result['records'])
    if case['expected'].startswith('ABWEISEN'):
        assert result['rejected'] or result['deferred'], result
    # Exact raw checksum vectors must be tested separately from schema results:
    # known invalid decimal JSON is intentionally represented without floats.


@pytest.mark.parametrize('vector', VECTORS, ids=lambda c: c['case'])
def test_canonical_vector(vector):
    payload = canonical(vector['input_without_checksum'])
    assert payload.hex() == vector['canonical_utf8_hex']
    assert len(payload) == vector['bytes']
    assert hashlib.sha256(payload).hexdigest() == vector['sha256']
    assert I.canonical(vector['input_without_checksum']) == payload
    assert (
        I.checksum({**vector['input_without_checksum'], 'checksum': 'ignored'})
        == vector['sha256']
    )
    assert (
        checksum({**vector['input_without_checksum'], 'checksum': 'ignored'})
        == vector['sha256']
    )


def sample(catalog):
    return json.loads((FIXTURES / 'inventory_examples/01_module.json').read_bytes())


def test_valid_neighbor_survives_bad_record(catalog):
    doc = sample(catalog)
    bad = deepcopy(doc['records'][0])
    bad['id'] = 'invalid'
    doc['records'].append(seal(bad))
    result = I.validate_file(canonical(doc), catalog=catalog)
    assert len(result['records']) == 1 and len(result['rejected']) == 1


@pytest.mark.parametrize(
    'payload,code',
    [
        (b'\xff', 'INV-E01'),
        (b'{"a":1,"a":2}', 'INV-E01'),
        (b'{"bad":"\\ud800"}', 'INV-E01'),
        (b' ' * (I.MAX_BYTES + 1), 'INV-E03'),
    ],
)
def test_file_level_invalid(payload, code):
    with pytest.raises(I.InventoryError) as error:
        I.decode(payload)
    assert error.value.code == code


def test_foreign_file_kind_rejected(catalog):
    doc = sample(catalog)
    doc['content_type'] = 'NTE_COMPARISONS'
    with pytest.raises(I.InventoryError, match='Dateiart'):
        I.decode(canonical(doc))


def test_limits_depth_header_record_count(catalog):
    doc = sample(catalog)
    doc['extra'] = 'x' * I.MAX_HEADER_BYTES
    with pytest.raises(I.InventoryError, match='INV-E05'):
        I.decode(canonical(doc))
    doc = sample(catalog)
    doc['records'] *= 2001
    with pytest.raises(I.InventoryError, match='INV-E03'):
        I.decode(canonical(doc))
    doc = sample(catalog)
    node = {}
    doc['extra'] = node
    for _ in range(22):
        node['next'] = {}
        node = node['next']
    with pytest.raises(I.InventoryError, match='INV-E03'):
        I.decode(canonical(doc))
    doc = sample(catalog)
    doc['records'][0]['extra'] = 'x' * I.MAX_RECORD_BYTES
    result = I.validate_file(canonical(doc), catalog=catalog)
    assert result['rejected'][0]['code'] == 'INV-E04'


def test_export_splits_all_records_without_truncation(catalog):
    record = sample(catalog)['records'][0]
    records = [
        dict(record, id=f'00000000-0000-4000-8000-{i:012d}') for i in range(2001)
    ]
    chunks = I.export_chunks(records, data_stamp(catalog), 'test')
    assert [len(json.loads(p)['records']) for p in chunks] == [2000, 1]
    assert [r['id'] for p in chunks for r in json.loads(p)['records']] == [
        r['id'] for r in records
    ]


def test_raw_checksum_precedes_extra_field_removal(catalog):
    doc = sample(catalog)
    doc['records'][0]['extra'] = 'eigene Quelle – Ä 😀'
    doc['records'][0] = seal(doc['records'][0])
    result = I.validate_file(canonical(doc), catalog=catalog)
    assert not result['records'][0]['modified']
    assert 'extra' not in result['records'][0]
    assert 'INV-S02' in {
        w['code'] for w in result['diagnostics'][result['records'][0]['id']]
    }


def test_ambiguous_input_ids_reject_only_group(catalog):
    doc = sample(catalog)
    duplicate = deepcopy(doc['records'][0])
    doc['records'].append(duplicate)
    other = deepcopy(duplicate)
    other['id'] = '11111111-1111-4111-8111-111111111111'
    doc['records'].append(seal(other))
    result = I.validate_file(canonical(doc), catalog=catalog)
    assert [r['id'] for r in result['records']] == [other['id']]
    assert len(result['rejected']) == 2
    assert all(r['code'] == 'INV-I01' for r in result['rejected'])


@pytest.mark.parametrize('bad', [None, [], 42, 'bad', {'bad': 'value'}, [{}]])
def test_malformed_record_is_local_not_uncaught(catalog, bad):
    doc = sample(catalog)
    broken = deepcopy(doc['records'][0])
    broken['main_stats'] = bad
    doc['records'].append(broken)
    # Give the broken row a separate identity so a malformed neighbor cannot
    # turn a well-formed same-ID row into an artificial identity conflict.
    broken['id'] = '11111111-1111-4111-8111-111111111111'
    result = I.validate_file(canonical(doc), catalog=catalog)
    assert len(result['records']) == 1 and len(result['rejected']) == 1


def test_non_string_source_ref_is_local(catalog):
    doc = sample(catalog)
    doc['records'][0]['rarity']['source_refs'] = [{}]
    result = I.validate_file(canonical(doc), catalog=catalog)
    assert result['rejected'][0]['code'] == 'INV-S03'


@pytest.mark.parametrize('kind', ['module', 'cartridge', 'ark', 'assignment'])
def test_exact_8192_byte_record_accepted_and_one_extra_byte_rejected(catalog, kind):
    path = next(
        (FIXTURES / 'inventory_examples').glob('size_max_' + kind.upper() + '*.json')
    )
    doc = json.loads(path.read_bytes())
    record = (
        next(r for r in doc['records'] if r['record_type'] == kind.upper())
        if 'records' in doc
        else doc
    )
    assert len(canonical(record)) == 8192
    I.validate_record(record, catalog=catalog)
    changed = deepcopy(record)
    # Preserve the raw size failure before any checksum/extra-field removal.
    changed['extra_byte'] = 'x'
    with pytest.raises(I.InventoryError, match='INV-E04'):
        I.validate_record(changed, catalog=catalog)


@pytest.mark.parametrize(
    'stamp,expected',
    [
        (None, None),
        ({'package_id': 'NTE_PATCH_1.6', 'package_sha256': 'A' * 64}, 'INV-T03'),
        ({'package_id': 'FREMD', 'package_sha256': 'B' * 64}, 'INV-T03'),
    ],
)
def test_review_stamp_is_provenance_never_an_extra_calculation_gate(
    catalog, stamp, expected
):
    doc = sample(catalog)
    if stamp is None:
        doc['records'][0]['data_stamp'] = {
            'package_id': 'NTE_PATCH_' + catalog['Patch'],
            'package_sha256': catalog['PayloadSHA256'],
        }
        doc['records'][0] = seal(doc['records'][0])
    else:
        doc['records'][0]['data_stamp'] = stamp
        doc['records'][0] = seal(doc['records'][0])
    result = I.validate_file(canonical(doc), catalog=catalog)
    assert result['records'] and not result['rejected']
    codes = {w['code'] for row in result['diagnostics'].values() for w in row}
    assert 'INV-T04' not in codes
    assert ('INV-T03' in codes) == (expected == 'INV-T03')
    assert result['records'][0]['data_stamp'] == doc['records'][0]['data_stamp']


@pytest.mark.parametrize(
    'stamp',
    [
        {'package_id': 'X', 'package_sha256': 'bad'},
        {'package_id': 'X', 'package_sha256': 'A' * 64, 'extra': 'not allowed'},
    ],
)
def test_malformed_stamp_still_rejected_locally(catalog, stamp):
    doc = sample(catalog)
    doc['records'][0]['data_stamp'] = stamp
    doc['records'][0] = seal(doc['records'][0])
    result = I.validate_file(canonical(doc), catalog=catalog)
    assert result['rejected'][0]['code'] == 'INV-S01'


def test_frozen_exact_4096_header_and_next_byte(catalog):
    doc = json.loads(
        (FIXTURES / 'inventory_examples/size_max_HEADER.json').read_bytes()
    )
    assert len(I.canonical({**doc, 'records': []})) == 4096
    assert I.validate_file(I.canonical(doc), catalog=catalog)['records'] == []
    doc['size_padding'] += 'x'
    with pytest.raises(I.InventoryError, match='INV-E05'):
        I.decode(I.canonical(doc))
