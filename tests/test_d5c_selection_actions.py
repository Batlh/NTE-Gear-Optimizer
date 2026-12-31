"""UI-only values and explicit provenance reset; no invented game numbers."""

from copy import deepcopy

import pytest

from nte_gear_optimizer_app.ark_values_display import ark_values
from nte_gear_optimizer_app.comparison_actions import has_unsaved, start_new
from nte_gear_optimizer_app.comparison_storage import (
    ComparisonStore,
    data_stamp,
    seal,
    snapshot,
)
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
from nte_gear_optimizer_app.viewmodel import ComparisonViewModel


@pytest.mark.parametrize(
    'identifier,secondary',
    [
        ('ARK_FAR_SIDE_OF_THE_MOON', 'Krit-Schaden 48 %'),
        ('ARK_CRIME_AND_PUNISHMENT', 'Krit-Rate 24 %'),
        ('ARK_E8_Q', 'Krit-Rate 24 %'),
    ],
)
def test_current_values_from_bound_catalog(identifier, secondary):
    catalog = load_extended_catalog()
    before = deepcopy(catalog)
    assert (
        ark_values(catalog, identifier, '80')
        == 'Stufe 80: Grund-ANG 570 · ' + secondary
    )
    for level in ('1', '79'):
        assert (
            ark_values(catalog, identifier, level)
            == 'Werte unter Stufe 80 sind unbekannt.'
        )
    assert ark_values(catalog, identifier, '') == 'Stufe nicht angegeben.'
    for level in ('80,8', '80.8', '-1', '81'):
        assert ark_values(catalog, identifier, level) == ''
    assert catalog == before


def test_legacy_and_missing_never_show_old_numbers_as_current():
    catalog = load_extended_catalog()
    identifier = next(
        r['ArkID']
        for r in catalog['Arks']
        if r.get('DataStatus') == 'V028_UNVERIFIED_FOR_15'
    )
    for level in ('', '1', '80'):
        assert (
            ark_values(catalog, identifier, level)
            == 'Grundwerte für Patch 1.6 ungeprüft. Ältere Werte stehen unter „Alte Daten ansehen“.'
        )
    assert ark_values(catalog, None, '80') == ''
    c = deepcopy(catalog)
    r = next(r for r in c['Arks'] if r['ArkID'] == 'ARK_E8_Q')
    r['SecondaryValue'] = None
    assert ark_values(c, r['ArkID'], '80') == 'Stufe 80: Grund-ANG 570'


def test_new_comparison_resets_only_current_and_preserves_old_stamp(tmp_path):
    vm = ComparisonViewModel(load_extended_catalog())
    store = ComparisonStore(tmp_path, vm.catalog, 'synthetic').load()
    assert not has_unsaved(vm, store)
    vm.choose_character('AKANE')
    vm.ark_level = '80'
    assert has_unsaved(vm, store)
    store.save_current(vm)
    old = deepcopy(store.current)
    old['data_stamp'] = {'package_id': 'OLDER', 'package_sha256': 'A' * 64}
    store.commit(current=seal(old), replace_current=True)
    named = store.save_named(vm, 'Synthetic older')
    assert named['data_stamp'] == old['data_stamp']
    assert not has_unsaved(vm, store)
    vm.ark_level = '79'
    assert has_unsaved(vm, store)
    store.save_current(vm, edited=True)
    assert store.current['data_stamp'] == old['data_stamp']
    records_before = deepcopy(store.records)
    start_new(vm, store)
    assert vm.step == 0 and vm.character_id is None and vm.ark_id is None
    assert vm.ark_level == '' and vm.last_result is None
    assert store.current['data_stamp'] == data_stamp(vm.catalog)
    assert not store.current.get('inventory_refs')
    assert store.records == records_before
    assert not has_unsaved(vm, store)
    assert (
        ComparisonStore(tmp_path, vm.catalog, 'synthetic').load().records
        == records_before
    )


def test_new_failure_keeps_model_and_origin(tmp_path, monkeypatch):
    vm = ComparisonViewModel(load_extended_catalog())
    store = ComparisonStore(tmp_path, vm.catalog, 'synthetic').load()
    vm.choose_character('AKANE')
    store.save_current(vm)
    state, origin = snapshot(vm), deepcopy(store.current)

    def failed(*args, **kwargs):
        raise OSError('synthetic write failure')

    monkeypatch.setattr(store, 'save_current', failed)
    with pytest.raises(OSError):
        start_new(vm, store)
    assert snapshot(vm) == state and store.current == origin


def test_missing_value_ci_fixture_restores_exact_catalog_and_rejects_other_cases():
    from types import SimpleNamespace
    from d5c_display_fixtures import apply

    catalog = load_extended_catalog()
    original = deepcopy(catalog)
    adapter = SimpleNamespace(vm=ComparisonViewModel(catalog))
    try:
        apply(adapter, 'missing_secondary')
        assert (
            ark_values(adapter.vm.catalog, 'ARK_E8_Q', '80')
            == 'Stufe 80: Grund-ANG 570'
        )
        assert catalog == original
        with pytest.raises(ValueError):
            apply(adapter, 'arbitrary_value')
    finally:
        apply(adapter, 'restore')
    assert adapter.vm.catalog is catalog and catalog == original
