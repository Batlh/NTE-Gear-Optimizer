"""Data provenance belongs to the saved-comparison identity."""

from copy import deepcopy
from nte_gear_optimizer_app.comparison_actions import has_unsaved
from nte_gear_optimizer_app.comparison_storage import ComparisonStore, seal
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
from nte_gear_optimizer_app.viewmodel import ComparisonViewModel


def test_equal_values_with_different_stamp_require_confirmation(tmp_path):
    vm = ComparisonViewModel(load_extended_catalog())
    store = ComparisonStore(tmp_path, vm.catalog, 'SYNTHETIC').load()
    vm.choose_character('AKANE')
    store.save_current(vm)
    old = deepcopy(store.current)
    old['data_stamp'] = {'package_id': 'SYNTHETIC_OLD', 'package_sha256': 'A' * 64}
    store.commit(current=seal(old), replace_current=True)
    store.save_named(vm, 'Synthetic saved comparison')
    assert not has_unsaved(vm, store)
    new = deepcopy(store.current)
    new['data_stamp'] = {'package_id': 'SYNTHETIC_NEW', 'package_sha256': 'B' * 64}
    store.commit(current=seal(new), replace_current=True)
    assert has_unsaved(vm, store)


def test_latest_saved_match_uses_actual_time_and_does_not_mutate_records(tmp_path):
    from nte_gear_optimizer_app.comparison_actions import (
        matching_saved,
        saved_comparison_notice,
    )

    vm = ComparisonViewModel(load_extended_catalog())
    store = ComparisonStore(tmp_path, vm.catalog, 'SYNTHETIC').load()
    vm.choose_character('AKANE')
    store.save_named(vm, 'Synthetic earlier')
    store.save_named(vm, 'Synthetic later')
    records = deepcopy(store.records)
    records[0]['updated_utc'] = '2027-01-01T04:00:00+02:00'
    records[1]['updated_utc'] = '2027-01-01T03:30:00+00:00'
    store.records = records
    before = deepcopy(store.records)
    assert matching_saved(vm, store)['name'] == 'Synthetic later'
    assert 'Synthetic later' in saved_comparison_notice(vm, store)
    assert store.records == before
