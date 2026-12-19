"""Import once, unchanged bytes, and exact memo boundaries; no local UI."""

from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
import json
import pytest
from nte_gear_optimizer_app import inventory_codec as I
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
from nte_gear_optimizer_app.import_control import ImportControl, ImportCancelled


@pytest.fixture
def prepared(tmp_path):
    raw = (
        Path(__file__).parent
        / 'fixtures/inventory_2c2/inventory_examples/01_module.json'
    ).read_bytes()
    return InventoryStore(tmp_path, load_extended_catalog(), '2C3b'), raw


def test_exact_import_uses_one_record_check(prepared):
    store, raw = prepared
    with patch.object(I, 'validate_record', wraps=I.validate_record) as validate:
        plan = store.plan_import(raw)
        store.apply_import(plan, {})
    assert validate.call_count == 1 and len(store.records) == 1


def test_changed_plan_does_not_bypass_validator(prepared):
    store, raw = prepared
    plan = store.plan_import(raw)
    plan['additions'][0]['main_stats']['STAT_ATK']['value']['value'] = '-999'
    with pytest.raises(I.InventoryError):
        store.apply_import(plan, {})
    assert not store.path.exists()


def test_foreign_plan_gets_full_validation(prepared):
    store, raw = prepared
    plan = deepcopy(store.plan_import(raw))
    with patch.object(I, 'validate_record', wraps=I.validate_record) as validate:
        store.apply_import(plan, {})
    assert validate.call_count == 1


def test_context_change_gets_full_validation(prepared):
    store, raw = prepared
    plan = store.plan_import(raw)
    store.catalog = deepcopy(store.catalog)
    store.catalog['synthetic_context_change'] = 'test'
    with patch.object(I, 'validate_record', wraps=I.validate_record) as validate:
        store.apply_import(plan, {})
    assert validate.call_count == 1


def test_unchanged_import_preserves_every_file(prepared):
    store, raw = prepared
    store.apply_import(store.plan_import(raw), {})
    before = {
        p.relative_to(store.directory).as_posix(): p.read_bytes()
        for p in store.directory.rglob('*')
        if p.is_file()
    }
    control = ImportControl()
    summary = store.apply_import(
        store.plan_import(raw, control=control), {}, control=control
    )
    after = {
        p.relative_to(store.directory).as_posix(): p.read_bytes()
        for p in store.directory.rglob('*')
        if p.is_file()
    }
    assert before == after and not control.committing and control.stage != 'Speichere'
    assert summary[0]['result'] == 'übersprungen'


def test_cancel_before_cached_commit_still_adopts_nothing(prepared):
    store, raw = prepared
    control = ImportControl()
    plan = store.plan_import(raw, control=control)
    control.cancel()
    with pytest.raises(ImportCancelled):
        store.apply_import(plan, {}, control=control)
    assert not store.path.exists() and not store.records


def test_progress_never_decreases_between_phases():
    c = ImportControl()
    states = []
    c.phase(1, 2, 'Prüfe Stücke')
    for i in [0, 1, 2]:
        c.progress(i, 2)
        states.append(c.snapshot())
    c.phase(2, 2, 'Gleiche Bestand ab')
    for i in [0, 1, 2]:
        c.progress(i, 2)
        states.append(c.snapshot())
    assert [s['current'] for s in states] == sorted(s['current'] for s in states)
    assert states[-1]['step'] == 2 and states[-1]['current'] == states[-1]['total'] == 4


def test_app_version_change_keeps_own_cache(prepared):
    store, raw = prepared
    store.apply_import(store.plan_import(raw), {})
    reloaded = InventoryStore(
        store.directory.parent, store.catalog, 'a-new-app-version'
    )
    with patch.object(
        reloaded,
        '_validate_group',
        side_effect=AssertionError('unexpected full validation'),
    ):
        reloaded.load()
    assert reloaded.records == store.records


def test_cached_copy_is_not_mutated_by_relation_diagnostics(prepared):
    store, raw = prepared
    plan = store.plan_import(raw)
    memo = deepcopy(store._import_validation[2])
    store.apply_import(plan, {})
    assert memo and store._import_validation is None


@pytest.mark.parametrize('variant', ['checksum', 'extra', 'unknown'])
def test_normalized_record_warnings_match_full_reference(prepared, variant):
    store, raw = prepared
    doc = json.loads(raw)
    if variant == 'checksum':
        doc['records'][0]['checksum'] = '0' * 64
    elif variant == 'extra':
        doc['records'][0]['synthetic_unknown_extra'] = 'synthetic non-fact metadata'
    else:
        doc = json.loads(
            (
                Path(__file__).parent
                / 'fixtures/inventory_2c2/inventory_examples/06_unknown_values.json'
            ).read_bytes()
        )
    with patch.object(I, 'validate_record', wraps=I.validate_record) as validate:
        plan = store.plan_import(I.canonical(doc))
        normalized = plan['additions'][0]
        store.apply_import(plan, {})
    assert validate.call_count == 1
    expected_record, expected_warnings = I.validate_record(
        json.loads(I.canonical(normalized)), catalog=store.catalog
    )
    assert store.records == [expected_record]
    assert store.diagnostics[normalized['id']] == expected_warnings


def test_progress_completes_when_merge_has_fewer_rows_than_input():
    c = ImportControl()
    values = []
    c.phase(1, 2, 'Prüfe Stücke')
    for i in range(5):
        c.progress(i, 4)
        values.append(c.snapshot()['progress_percent'])
    c.phase(2, 2, 'Gleiche Bestand ab')
    for i in range(3):
        c.progress(i, 2)
        values.append(c.snapshot()['progress_percent'])
    assert values == sorted(values) and values[-1] == 100
