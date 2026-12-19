"""Cancellation, transaction boundary and unchanged inventory validation."""

from copy import deepcopy
import json
from pathlib import Path
from threading import Thread, Event
import pytest
from nte_gear_optimizer_app.import_control import (
    ImportControl,
    ImportCancelled,
    summary_counts,
    summary_text,
)
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app import inventory_codec as I
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog


@pytest.fixture
def prepared(tmp_path):
    catalog = load_extended_catalog()
    payload = (
        Path(__file__).parent
        / 'fixtures/inventory_2c2/inventory_examples/01_module.json'
    ).read_bytes()
    return InventoryStore(tmp_path, catalog, '2C3'), payload


def test_cancel_during_actual_validation_does_not_create_file(prepared):
    store, payload = prepared
    control = ImportControl()
    original = control.progress

    def progress(*args):
        original(*args)
        control.cancel()
        control.check()

    control.progress = progress
    with pytest.raises(ImportCancelled):
        store.plan_import(payload, control=control)
    assert store.records == [] and not store.path.exists()


def test_cancel_at_last_gate_keeps_previous_generation_and_memory(prepared):
    store, payload = prepared
    store.apply_import(store.plan_import(payload), {})
    previous = store.path.read_bytes()
    records = deepcopy(store.records)
    changed = json.loads(payload)
    changed['records'][0]['id'] = '8e65b6c1-d5c3-4f66-9290-212f71eb9330'
    changed['records'][0] = I.seal(changed['records'][0])
    payload = I.canonical(changed)
    control = ImportControl()
    original = control.before_commit

    def gate():
        control.cancel()
        original()

    control.before_commit = gate
    with pytest.raises(ImportCancelled):
        store.apply_import(store.plan_import(payload), {}, control=control)
    assert store.path.read_bytes() == previous and store.records == records


def test_success_progress_and_original_rejections(prepared):
    store, payload = prepared
    control = ImportControl()
    plan = store.plan_import(payload, control=control)
    assert control.snapshot()['total'] == 2
    store.apply_import(plan, {}, control=control)
    assert control.snapshot()['committing'] and len(store.records) == 1
    bad = json.loads(payload)
    bad['records'][0]['main_stats']['STAT_ATK']['value']['value'] = '-999'
    rejected = store.plan_import(I.canonical(bad), control=ImportControl())
    assert len(rejected['rejected']) == 1


def test_cancel_and_commit_gate_have_one_winner():
    control = ImportControl()
    waiting, proceed = Event(), Event()
    errors = []

    def worker():
        waiting.set()
        proceed.wait(2)
        try:
            control.before_commit()
        except ImportCancelled:
            errors.append('cancelled')

    thread = Thread(target=worker)
    thread.start()
    assert waiting.wait(2) and control.cancel()
    proceed.set()
    thread.join(2)
    assert errors == ['cancelled'] and not control.committing
    committed = ImportControl()
    committed.before_commit()
    assert not committed.cancel() and not committed.cancelled


def test_summary_counts_are_pieces_not_warning_count():
    rows = [
        {'result': x}
        for x in [
            'übernommen',
            'markiert',
            'abgewiesen',
            'übersprungen',
            'zurückgestellt',
        ]
    ]
    counts = summary_counts(rows)
    assert counts == dict(accepted=1, marked=1, rejected=1, skipped=1, deferred=1)
    assert (
        summary_text(counts)
        == '1 übernommen / 1 markiert / 1 abgewiesen / 1 übersprungen / 1 zurückgestellt'
    )


def test_validator_output_owns_nested_values(prepared):
    store, payload = prepared
    doc = json.loads(payload)
    original = deepcopy(doc['records'][0])
    result, _ = I.validate_record(doc['records'][0], catalog=store.catalog)
    result['sources']['new'] = {'kind': 'SYNTHETIC'}
    assert doc['records'][0] == original


def test_comparison_cancel_gate_rolls_back(tmp_path):
    from nte_gear_optimizer_app.comparison_storage import (
        ComparisonStore,
        make_record,
        envelope,
        data_stamp,
        canonical,
    )
    from nte_gear_optimizer_app.viewmodel import ComparisonViewModel

    catalog = load_extended_catalog()
    vm = ComparisonViewModel(catalog)
    vm.choose_character(catalog['Characters'][0]['CharacterID'])
    store = ComparisonStore(tmp_path, catalog, '2C3')
    record = make_record(vm, 'Test', data_stamp(catalog))
    payload = canonical(envelope([record], data_stamp(catalog), 'test'))
    control = ImportControl()
    original = control.before_commit

    def gate():
        control.cancel()
        original()

    control.before_commit = gate
    with pytest.raises(ImportCancelled):
        store.import_file(payload, control=control)
    assert store.records == [] and not store.path.exists()


def test_conflict_copy_reports_actual_stored_identity(prepared):
    store, payload = prepared
    store.apply_import(store.plan_import(payload), {})
    doc = json.loads(payload)
    doc['records'][0]['main_stats']['STAT_ATK']['value']['value'] = '85'
    doc['records'][0] = I.seal(doc['records'][0])
    plan = store.plan_import(I.canonical(doc))
    original = doc['records'][0]['id']
    result = store.apply_import(plan, {original: 'copy'})
    row = next(row for row in result if row['result'] == 'copy')
    assert row['stored_id'] != original
    assert row['stored_id'] in {record['id'] for record in store.records}
