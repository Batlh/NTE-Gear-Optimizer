"""Direct contract boundary probes beyond the frozen Research examples."""

from copy import deepcopy
import json
from pathlib import Path
import pytest
from nte_gear_optimizer_app import inventory_codec as I
from nte_gear_optimizer_app.comparison_storage import canonical, seal, data_stamp
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
from nte_gear_optimizer_app.inventory_draft import fact, SOURCE, SOURCE_ID
from nte_gear_optimizer_app.inventory_store import InventoryStore

F = Path(__file__).parent / 'fixtures/inventory_2c2/inventory_examples'


@pytest.fixture(scope='module')
def catalog():
    return load_extended_catalog()


def example(name):
    return json.loads((F / name).read_bytes())


@pytest.mark.parametrize('version', [0, -1, 2, True, '1'])
def test_unknown_transport_version_not_migrated(catalog, version):
    doc = example('01_module.json')
    doc['format_version'] = version
    with pytest.raises(I.InventoryError, match='INV-E02'):
        I.decode(canonical(doc))


@pytest.mark.parametrize(
    'value', ['-1', '+1', '1e2', '1,5', 'NaN', ' 5', '01', 'Infinity']
)
def test_invalid_decimal_tokens_are_local(catalog, value):
    doc = example('01_module.json')
    doc['records'][0]['main_stats']['STAT_ATK']['value']['value'] = value
    result = I.validate_file(canonical(doc), catalog=catalog)
    assert result['rejected'][0]['code'] == 'INV-V01'


def test_wrong_substat_unit_rejected_without_new_roll_bounds(catalog):
    doc = example('01_module.json')
    doc['records'][0]['substats'][0]['unit']['value'] = 'PERCENT_POINTS'
    assert (
        I.validate_file(canonical(doc), catalog=catalog)['rejected'][0]['code']
        == 'INV-V02'
    )
    assert I.evidence()['hard_substat_bounds'] is None
    assert I.evidence()['rarity_specific_enhancement_caps'] is None
    doc = example('01_module.json')
    doc['records'][0]['substats'][0]['value']['value'] = '999999'
    doc['records'][0]['enhancement_level']['value'] = 999
    result = I.validate_file(canonical(doc), catalog=catalog)
    assert result['records'] and not result['rejected']
    codes = {w['code'] for row in result['diagnostics'].values() for w in row}
    assert {'INV-V06', 'INV-V10'} <= codes


def test_unverified_table_difference_keeps_user_value(catalog):
    doc = example('24_unverified_table_difference.json')
    result = I.validate_file(canonical(doc), catalog=catalog)
    assert result['records'][0]['main_stats']['STAT_ATK']['value']['value'] == '85'
    hints = result['diagnostics'][result['records'][0]['id']]
    hint = next(w for w in hints if w['code'] == 'INV-V08')
    assert hint['source_record'] and hint['source_sha256']


@pytest.mark.parametrize('stage', range(7))
def test_ark_exact_stage_edges_and_no_extrapolation(catalog, stage):
    bounds = I.evidence()['ark_stage_domain'][stage]
    for level in (bounds['floor'], bounds['cap']):
        doc = example('03_ark.json')
        r = doc['records'][0]
        r['level']['value'] = level
        r['ascension_stage']['value'] = stage
        I.validate_record(seal(r), catalog=catalog)
    if stage:
        r['level']['value'] = bounds['floor'] - 1
        with pytest.raises(I.InventoryError, match='INV-A02'):
            I.validate_record(seal(r), catalog=catalog)


def test_unknown_ark_point_never_changes_observed_values(catalog):
    doc = example('03_ark.json')
    r = doc['records'][0]
    r['level']['value'] = 45
    r['ascension_stage']['value'] = 3
    checked, hints = I.validate_record(seal(r), catalog=catalog)
    assert checked['main_stat']['value']['value'] == r['main_stat']['value']['value']
    assert 'INV-A04' in {w['code'] for w in hints}


def test_unknown_build_is_retained_and_can_be_rebound_without_new_identity(
    tmp_path, catalog
):
    doc = example('04_cross_build_reuse.json')
    store = InventoryStore(tmp_path, catalog, 'test')
    store.apply_import(store.plan_import(canonical(doc)), {})
    assert len(store.records) == 1 and len(store.deferred) == 2
    exported = json.loads(store.export()[0])
    assert len(exported['records']) == 3
    loaded = InventoryStore(tmp_path, catalog, 'test').load()
    assert len(loaded.deferred) == 2
    row = deepcopy(loaded.deferred[0]['record'])
    identifier = row['id']
    loaded.build_ids = {'new-build'}
    row['build_id'] = fact('new-build')
    from nte_gear_optimizer_app.inventory_draft import SOURCE, SOURCE_ID

    row['sources'][SOURCE_ID] = deepcopy(SOURCE)
    loaded.put(row, edited=True)
    assert any(r['id'] == identifier for r in loaded.records)
    assert not any(r['record']['id'] == identifier for r in loaded.deferred)
    assert len(loaded.deferred) == 1


def test_archived_assignment_does_not_conflict_with_replacement(tmp_path, catalog):
    doc = example('05_equipped_and_planned.json')
    store = InventoryStore(
        tmp_path, catalog, 'test', build_ids={'synthetic-build-1', 'synthetic-build-2'}
    )
    store.apply_import(store.plan_import(canonical(doc)), {})
    equipped = next(
        r
        for r in store.records
        if r['record_type'] == 'ASSIGNMENT' and r['relationship'] == 'EQUIPPED'
    )
    store.archive(equipped['id'])
    other = deepcopy(equipped)
    other['id'] = '11111111-1111-4111-8111-111111111111'
    store.put(seal(other), edited=True)
    assert any(r['id'] == other['id'] for r in store.records)
    assert not any(r['record']['id'] == other['id'] for r in store.deferred)


def test_unknown_ark_axes_retained_with_a03(catalog):
    doc = example('03_ark.json')
    ark = next(r for r in doc['records'] if r['record_type'] == 'ARK')
    ark['sources'][SOURCE_ID] = deepcopy(SOURCE)
    for key in ('level', 'ascension_stage', 'mixing'):
        ark[key] = fact()
    result = I.validate_file(canonical(doc), catalog=catalog)
    assert result['records'] and not result['rejected']
    assert 'INV-A03' in {w['code'] for w in result['diagnostics'][ark['id']]}


def test_unknown_character_type_is_local_hint_for_planned_ark(catalog):
    doc = example('31_ark_type_mismatch.json')
    assignment = next(r for r in doc['records'] if r['record_type'] == 'ASSIGNMENT')
    assignment['sources'][SOURCE_ID] = deepcopy(SOURCE)
    assignment['character_id'] = fact()
    assignment['awakening_stage'] = fact()
    assignment['awakening_selection'] = fact()
    result = I.validate_file(
        canonical(doc),
        catalog=catalog,
        build_ids=('synthetic-build-1', 'synthetic-build-2'),
    )
    assert any(r['id'] == assignment['id'] for r in result['records'])
    assert 'INV-A06' in {w['code'] for w in result['diagnostics'][assignment['id']]}


@pytest.mark.parametrize('relationship', ['EQUIPPED', 'PLANNED'])
def test_missing_required_assignment_context_is_r06(catalog, relationship):
    doc = example('31_ark_type_mismatch.json')
    assignment = next(r for r in doc['records'] if r['record_type'] == 'ASSIGNMENT')
    assignment['sources'][SOURCE_ID] = deepcopy(SOURCE)
    assignment['relationship'] = relationship
    assignment['character_id'] = fact()
    assignment['build_id'] = fact()
    assignment['awakening_stage'] = fact()
    assignment['awakening_selection'] = fact()
    result = I.validate_file(canonical(doc), catalog=catalog)
    assert any(r['code'] == 'INV-R06' for r in result['rejected'])
    assert any(r['record_type'] == 'ARK' for r in result['records'])
