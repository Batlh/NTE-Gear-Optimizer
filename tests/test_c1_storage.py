"""Real model/store tests, temporary app-private fixtures only."""

from copy import deepcopy
import json
from pathlib import Path
import time

import pytest
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
from nte_gear_optimizer_app.viewmodel import ComparisonViewModel
from nte_gear_optimizer_app import comparison_storage as S


@pytest.fixture
def vm():
    model = ComparisonViewModel(load_extended_catalog())
    model.choose_character(model.catalog['Characters'][0]['CharacterID'])
    model.overrides = {
        'ProfileType': 'DAMAGE',
        'ScalingStat': 'ANG',
        'CritEligible': 'FALSE',
        'BreakEligible': 'FALSE',
        'CycleType': 'NONE',
    }
    model.current = {
        'ScaleDirect': '2560',
        'UniversalPP': '1,5',
        'ElementPP': '',
        'SkillPP': None,
    }
    model.item_x = {'ScaleDirect': '10', 'UniversalPP': '0'}
    model.item_y = {'ScaleDirect': '20', 'UniversalPP': '0'}
    model.step = 2
    return model


def store(tmp_path, vm):
    return S.ComparisonStore(tmp_path, vm.catalog, '0.29 2C-1')


def record(vm, name='Änderung – ü ß 🥝'):
    return S.make_record(
        vm,
        name,
        S.data_stamp(vm.catalog),
        identifier='fixed',
        now='2026-12-11T00:00:00+00:00',
    )


def payload(vm, records):
    return S.canonical(S.envelope(records, S.data_stamp(vm.catalog), 'test'))


def test_roundtrip_canonical_and_restore_no_results(tmp_path, vm):
    state = S.snapshot(vm)
    target = ComparisonViewModel(vm.catalog)
    S.restore(target, state)
    assert S.snapshot(target) == state
    assert target.last_result is None
    a = store(tmp_path, vm)
    a.save_named(vm, 'Änderung – ü ß 🥝')
    before = a.export()
    a.save()
    b = store(tmp_path, vm).load()
    assert b.export() == before
    assert 'last_result' not in before.decode()
    assert b.records[0]['name'] == 'Änderung – ü ß 🥝'
    assert b.records[0]['state']['current']['UniversalPP'] == '1.5'
    assert b.records[0]['state']['input_status']['current.ElementPP']['kind'] == 'EMPTY'
    assert b.records[0]['state']['input_status']['current.SkillPP']['kind'] == 'UNKNOWN'


def test_atomic_crash_keeps_last_good(tmp_path, vm, monkeypatch):
    a = store(tmp_path, vm)
    a.save_named(vm, 'alt')
    before = a.path.read_bytes()
    real = S.os.replace

    def fail(source, dest):
        if Path(dest) == a.path:
            raise OSError('simulated power loss')
        real(source, dest)

    monkeypatch.setattr(S.os, 'replace', fail)
    with pytest.raises(OSError):
        a.save_named(vm, 'neu')
    assert a.path.read_bytes() == before
    assert a.path.with_suffix('.json.bak').read_bytes() == before
    assert store(tmp_path, vm).load().records[0]['name'] == 'alt'


@pytest.mark.parametrize('good_backup', [True, False])
def test_corrupt_primary_preserved_backup_or_empty(tmp_path, vm, good_backup):
    a = store(tmp_path, vm)
    a.save_named(vm, 'alt')
    a.save()
    a.path.write_bytes(b'broken')
    if not good_backup:
        a.path.with_suffix('.json.bak').write_bytes(b'also broken')
    b = store(tmp_path, vm).load()
    assert bool(b.records) is good_backup
    assert any(p.read_bytes() == b'broken' for p in tmp_path.glob('*.corrupt.*'))
    assert b.notices


def test_future_format_never_overwritten(tmp_path, vm):
    a = store(tmp_path, vm)
    doc = S.envelope([], S.data_stamp(vm.catalog), 'future')
    doc['format_version'] = 999
    a.path.write_bytes(S.canonical(doc))
    before = a.path.read_bytes()
    a.load()
    with pytest.raises(S.FutureFormat):
        a.save()
    assert a.path.read_bytes() == before


def test_explicit_v1_migration(tmp_path, vm):
    r = record(vm)
    r['format_version'] = 1
    r = S.seal(r)
    doc = S.envelope([r], S.data_stamp(vm.catalog), 'old')
    doc['format_version'] = 1
    a = store(tmp_path, vm)
    a.path.write_bytes(S.canonical(doc))
    a.load()
    a.save()
    assert S.decode(a.path.read_bytes())['format_version'] == S.FORMAT_VERSION
    assert a.records[0]['format_version'] == S.FORMAT_VERSION
    assert not a.records[0]['modified']


def test_mixed_valid_invalid_unknown_ids_keeps_good(vm):
    good = record(vm)
    bad = deepcopy(good)
    bad['state']['character_id'] = 'BAD'
    r = S.import_records(payload(vm, [bad, good]), vm.catalog)
    assert len(r['records']) == len(r['rejected']) == 1
    assert 'Unbekannte ID' in r['rejected'][0]['reason']


@pytest.mark.parametrize(
    'bad',
    ['negative', 'float', 'noncanonical', 'level', 'override', 'relation', 'status'],
)
def test_domain_errors_per_record(vm, bad):
    r = record(vm)
    if bad == 'negative':
        r['state']['item_x']['ScaleDirect'] = '-1'
    if bad == 'float':
        r['state']['item_x']['ScaleDirect'] = 1.5
    if bad == 'noncanonical':
        r['state']['item_x']['ScaleDirect'] = '1.50'
    if bad == 'level':
        r['state']['ark_level'] = '81'
        r['state']['input_status']['ark_level'] = {'kind': 'VALUE'}
    if bad == 'override':
        r['state']['overrides']['CycleType'] = ['BAD']
    if bad == 'relation':
        r['state']['profile_id'] = vm.catalog['Profiles'][0]['BuildProfileID']
        r['state']['character_id'] = None
    if bad == 'status':
        r['state']['input_status']['item_x.ScaleDirect'] = []
    result = S.import_records(payload(vm, [r]), vm.catalog)
    assert len(result['rejected']) == 1


def test_tamper_marker_survives_rename_autosave_export_save_as(tmp_path, vm):
    r = record(vm)
    r['state']['item_x']['ScaleDirect'] = '11'
    a = store(tmp_path, vm)
    result = a.import_file(payload(vm, [r]))
    assert result['marked'] == 1
    loaded = a.records[0]
    a.current = loaded
    S.restore(vm, loaded['state'])
    a.rename(loaded['id'], 'anderer Name')
    a.save_current(vm)
    a.save_named(vm, 'Kopie', edited=False)
    assert all(r['modified'] for r in a.records)
    assert all(r['modified'] for r in json.loads(a.export())['records'])
    vm.item_y['ScaleDirect'] = '99'
    a.save_current(vm, edited=True)
    a.save_named(vm, 'selbst bearbeitet', edited=True)
    assert a.current['modified'] is False
    assert a.records[-1]['modified'] is False
    assert a.records[0]['modified'] is True


def test_other_data_stamp_loads_with_notice(vm):
    r = record(vm)
    r['data_stamp']['package_id'] = 'OLDER'
    r = S.seal(r)
    result = S.import_records(payload(vm, [r]), vm.catalog)
    assert len(result['records']) == 1
    assert any('anderer Datenstand' in n for n in result['notices'])


def test_duplicate_names_suffix_and_overwrite_confirmation(tmp_path, vm):
    a = store(tmp_path, vm)
    a.save_named(vm, 'Name')
    with pytest.raises(S.StorageError, match='bestätigen'):
        a.save_named(vm, 'Name')
    a.save_named(vm, 'Name', overwrite=True)
    assert len(a.records) == 1
    result = a.import_file(payload(vm, [record(vm, 'Name')]))
    assert result['records'][0]['name'] == 'Name (2)'


def test_settings_separate_saved_default_off(tmp_path, vm):
    a = store(tmp_path, vm).load()
    assert not a.keep_screen_on
    a.save_settings(True)
    b = store(tmp_path, vm).load()
    assert b.keep_screen_on
    assert b.records == []


def test_limits_and_unknown_fields(vm):
    for data in [b' ' * (S.MAX_BYTES + 1), b'[' * 1200, b'{"a":1,"a":2}']:
        with pytest.raises(S.StorageError):
            S.import_records(data, vm.catalog)
    doc = S.envelope(
        [record(vm)] * (S.MAX_RECORDS + 1), S.data_stamp(vm.catalog), 'test'
    )
    with pytest.raises(S.StorageError):
        S.decode(S.canonical(doc))
    r = record(vm)
    r['extra'] = 'ignored'
    r['state']['extra'] = 'ignored'
    r = S.seal(r)
    result = S.import_records(payload(vm, [r]), vm.catalog)
    assert result['notices']
    assert (
        'extra' not in result['records'][0]
        and 'extra' not in result['records'][0]['state']
    )


def test_200_entries_load_measurement(tmp_path, vm, record_property):
    a = store(tmp_path, vm)
    a.records = [
        S.make_record(vm, str(i), S.data_stamp(vm.catalog)) for i in range(200)
    ]
    a.save()
    start = time.perf_counter()
    b = store(tmp_path, vm).load()
    ms = (time.perf_counter() - start) * 1000
    record_property('load_200_ms', ms)
    assert len(b.records) == 200 and not b.notices


def test_canonical_vector_unicode():
    assert (
        S.canonical({'z': None, 'ä': '–', 'a': '1.5'})
        == '{"a":"1.5","z":null,"ä":"–"}'.encode()
    )
    assert (
        S.checksum({'a': '1.5'})
        == '87d1686a3b72d474dd6a634812da8bd415587b9d0411af8c2399acd06b59ad61'
    )


def test_unknown_level_and_invalid_draft_roundtrip(vm):
    vm.ark_level = None
    vm.item_x['ScaleDirect'] = '-4'
    state = S.snapshot(vm)
    target = ComparisonViewModel(vm.catalog)
    S.restore(target, state)
    assert S.snapshot(target) == state
    result = S.import_records(payload(vm, [record(vm)]), vm.catalog)
    assert len(result['rejected']) == 1


def test_future_record_preserves_whole_local_file(tmp_path, vm):
    a = store(tmp_path, vm)
    r = record(vm)
    r['format_version'] = 999
    original = payload(vm, [S.seal(r)])
    a.path.write_bytes(original)
    a.load()
    with pytest.raises(S.FutureFormat):
        a.save()
    assert a.path.read_bytes() == original


@pytest.mark.parametrize(
    'bad_status', [None, [], 'VALUE', {'kind': []}, {'kind': 'WRONG'}]
)
def test_bad_status_does_not_crash_other_records(vm, bad_status):
    r = record(vm)
    r['state']['input_status']['white_panel_base'] = bad_status
    result = S.import_records(payload(vm, [r, record(vm)]), vm.catalog)
    assert len(result['rejected']) == len(result['records']) == 1


def test_json_depth_and_file_size_are_bounded(vm):
    doc = S.envelope([], S.data_stamp(vm.catalog), 'test')
    nested = {}
    doc['extra'] = nested
    for _ in range(S.MAX_DEPTH + 1):
        nested['x'] = {}
        nested = nested['x']
    with pytest.raises(S.StorageError, match='tief'):
        S.decode(S.canonical(doc))


def test_positive_cycle_domain_is_actual_core_domain(vm):
    vm.overrides['CycleType'] = 'BLOSSOM'
    assert not S.import_records(payload(vm, [record(vm)]), vm.catalog)['rejected']


def test_future_current_record_preserves_whole_local_file(tmp_path, vm):
    a = store(tmp_path, vm)
    r = record(vm)
    r['format_version'] = 999
    original = S.canonical(
        S.envelope([], S.data_stamp(vm.catalog), 'test', current=S.seal(r))
    )
    a.path.write_bytes(original)
    a.load()
    with pytest.raises(S.FutureFormat):
        a.save_current(vm)
    assert a.path.read_bytes() == original


def test_failed_named_commit_rolls_back_memory(tmp_path, vm, monkeypatch):
    a = store(tmp_path, vm)
    a.save_named(vm, 'alt')
    before = deepcopy(a.records)

    def fail(*args):
        raise OSError('disk unavailable')

    monkeypatch.setattr(S, 'atomic_write', fail)
    with pytest.raises(OSError):
        a.save_named(vm, 'neu')
    assert a.records == before


def test_float_rejects_only_affected_record(vm):
    bad = record(vm)
    bad['state']['item_x']['ScaleDirect'] = 1.5
    result = S.import_records(payload(vm, [bad, record(vm)]), vm.catalog)
    assert len(result['rejected']) == 1
    assert len(result['records']) == 1


def test_long_invalid_local_draft_not_silently_truncated(vm):
    vm.item_x['ScaleDirect'] = '8' * 200
    state = S.snapshot(vm)
    target = ComparisonViewModel(vm.catalog)
    S.restore(target, state)
    assert target.item_x['ScaleDirect'] == vm.item_x['ScaleDirect']


def test_invalid_float_neighbor_in_local_file_keeps_valid_records(tmp_path, vm):
    a = store(tmp_path, vm)
    bad = record(vm)
    bad['state']['item_x']['ScaleDirect'] = 1.5
    a.path.write_bytes(payload(vm, [bad, record(vm)]))
    a.load()
    assert len(a.records) == 1 and a.notices


def test_unknown_nested_fields_are_reported_discarded(vm):
    r = record(vm)
    r['state']['overrides']['future'] = 'ignored'
    r['state']['current']['FutureStat'] = '10'
    r['state']['input_status']['current.FutureStat'] = {'kind': 'VALUE'}
    r['state']['input_status']['current.ScaleDirect']['future'] = 'ignored'
    r = S.seal(r)
    result = S.import_records(payload(vm, [r]), vm.catalog)
    assert not result['rejected'] and result['notices']
    state = result['records'][0]['state']
    assert 'future' not in state['overrides']
    assert 'FutureStat' not in state['current']
    assert state['input_status']['current.ScaleDirect'] == {'kind': 'VALUE'}


@pytest.mark.parametrize('operation', ['current', 'rename', 'delete', 'import'])
def test_failed_operation_rolls_back_all_in_memory_state(
    tmp_path, vm, monkeypatch, operation
):
    a = store(tmp_path, vm)
    record_a = a.save_named(vm, 'old')
    a.save_current(vm)
    before = deepcopy((a.records, a.current))

    def fail(*args):
        raise OSError('disk unavailable')

    monkeypatch.setattr(S, 'atomic_write', fail)
    with pytest.raises(OSError):
        if operation == 'current':
            vm.current['UniversalPP'] = '99'
            a.save_current(vm, edited=True)
        elif operation == 'rename':
            a.rename(record_a['id'], 'new')
        elif operation == 'delete':
            a.delete(record_a['id'])
        else:
            a.import_file(payload(vm, [record(vm)]))
    assert (a.records, a.current) == before


def test_future_backup_is_never_overwritten_after_corrupt_primary(tmp_path, vm):
    a = store(tmp_path, vm)
    a.save_named(vm, 'old')
    doc = S.envelope([], S.data_stamp(vm.catalog), 'future')
    doc['format_version'] = 999
    backup = S.canonical(doc)
    a.path.with_suffix('.json.bak').write_bytes(backup)
    a.path.write_bytes(b'corrupt primary')
    b = store(tmp_path, vm).load()
    with pytest.raises(S.FutureFormat):
        b.save_current(vm)
    assert b.path.with_suffix('.json.bak').read_bytes() == backup
    assert any(
        p.read_bytes() == b'corrupt primary' for p in tmp_path.glob('*.corrupt.*')
    )


def test_unpaired_unicode_rejects_only_bad_record(vm):
    bad = record(vm)
    bad['name'] = '\ud800'
    # Escape it in physical UTF-8 JSON; decoding must not crash canonicalization.
    raw = json.dumps(
        S.envelope([bad, record(vm)], S.data_stamp(vm.catalog), 'test'),
        ensure_ascii=True,
    ).encode('utf-8')
    result = S.import_records(raw, vm.catalog)
    assert len(result['rejected']) == len(result['records']) == 1


def test_huge_integer_token_rejects_only_bad_record(vm):
    doc = S.envelope([record(vm), record(vm)], S.data_stamp(vm.catalog), 'test')
    doc['records'][0]['state']['step'] = 'HUGE_TOKEN'
    raw = json.dumps(doc).replace('"HUGE_TOKEN"', '9' * 5000).encode('utf-8')
    result = S.import_records(raw, vm.catalog)
    assert len(result['rejected']) == len(result['records']) == 1


def test_nontext_checksum_is_schema_error_for_record(vm):
    bad = record(vm)
    bad['checksum'] = False
    result = S.import_records(payload(vm, [bad, record(vm)]), vm.catalog)
    assert len(result['rejected']) == len(result['records']) == 1
