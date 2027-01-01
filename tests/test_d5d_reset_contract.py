"""Reset contract: input stages, origins, references, failed saves and hard exit."""

from copy import deepcopy
from pathlib import Path
import os, subprocess, sys
import pytest
from nte_gear_optimizer_app import comparison_actions as A, comparison_storage as S
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
from nte_gear_optimizer_app.viewmodel import ComparisonViewModel


@pytest.mark.parametrize('stage', range(4))
def test_each_input_stage_requires_confirmation_until_saved(tmp_path, stage):
    vm = ComparisonViewModel(load_extended_catalog())
    store = S.ComparisonStore(tmp_path, vm.catalog, 'SYNTHETIC').load()
    assert not A.has_unsaved(vm, store)
    vm.choose_character('AKANE')
    if stage >= 1:
        vm.choose_ark('ARK_E8_Q')
    if stage >= 2:
        vm.ark_level = '80'
    if stage >= 3:
        vm.current['ScaleDirect'] = '2560'
        vm.item_x['ScaleDirect'] = '10'
        vm.item_y['ScaleDirect'] = '20'
    store.save_current(vm)
    assert A.has_unsaved(vm, store)
    named = store.save_named(vm, 'Synthetic staged state')
    assert not A.has_unsaved(vm, store)
    before = S.canonical(store.records)
    expected = deepcopy(named)
    A.start_new(vm, store)
    assert store.records == [expected] and S.canonical(store.records) == before
    assert vm.character_id is None and vm.ark_id is None and vm.ark_level == ''
    assert store.current['data_stamp'] == S.data_stamp(vm.catalog)


def test_old_origin_match_then_explicit_adoption_requires_question(tmp_path):
    vm = ComparisonViewModel(load_extended_catalog())
    vm.choose_character('AKANE')
    store = S.ComparisonStore(tmp_path, vm.catalog, 'SYNTHETIC').load()
    store.save_current(vm)
    row = deepcopy(store.current)
    row['data_stamp'] = {'package_id': 'SYNTHETIC_OLD', 'package_sha256': 'A' * 64}
    store.commit(current=S.seal(row), replace_current=True)
    store.save_named(vm, 'Synthetic older origin')
    before = S.canonical(store.records)
    assert not A.has_unsaved(
        vm, store
    ) and 'Synthetic older origin' in A.saved_comparison_notice(vm, store)
    store.adopt_current_data_stamp(confirmed=True)
    assert A.has_unsaved(vm, store) and A.saved_comparison_notice(vm, store) == ''
    assert S.canonical(store.records) == before


def test_inventory_reference_is_part_of_saved_identity(tmp_path):
    from test_web_storage import store
    from nte_gear_optimizer_app.inventory_draft import new_record

    web = store(tmp_path)
    web.hydrate({})
    web.vm.choose_character('AKANE')
    item = new_record('MODULE', web.vm.catalog)
    web.inventory.put(item)
    web.operation({'op': 'store_take', 'id': item['id'], 'slot': 'y'})
    assert A.has_unsaved(web.vm, web.comparisons)
    web.operation({'op': 'store_named', 'name': 'Synthetic reference'})
    assert not A.has_unsaved(web.vm, web.comparisons)
    before = S.canonical(web.comparisons.records)
    row = deepcopy(web.comparisons.current)
    row['inventory_refs'] = {}
    web.comparisons.commit(current=S.seal(row), replace_current=True)
    assert A.has_unsaved(web.vm, web.comparisons)
    assert S.canonical(web.comparisons.records) == before


@pytest.mark.parametrize('name', ['', 'X' * 41, 'Synthetic existing'])
def test_bad_or_conflicting_save_before_reset_preserves_draft(tmp_path, name):
    vm = ComparisonViewModel(load_extended_catalog())
    vm.choose_character('AKANE')
    store = S.ComparisonStore(tmp_path, vm.catalog, 'SYNTHETIC').load()
    store.save_current(vm)
    store.save_named(vm, 'Synthetic existing')
    vm.ark_level = '80'
    store.save_current(vm, edited=True)
    before = S.canonical(store.records)
    current = deepcopy(store.current)
    state = S.snapshot(vm)
    with pytest.raises(S.StorageError):
        store.save_named(vm, name)
    assert (
        S.canonical(store.records) == before
        and store.current == current
        and S.snapshot(vm) == state
    )
    assert A.has_unsaved(vm, store)


def test_actual_process_exit_before_atomic_commit_keeps_last_durable_draft(tmp_path):
    vm = ComparisonViewModel(load_extended_catalog())
    vm.choose_character('AKANE')
    vm.ark_level = '80'
    store = S.ComparisonStore(tmp_path, vm.catalog, 'SYNTHETIC').load()
    store.save_current(vm)
    store.save_named(vm, 'Synthetic durable')
    before = store.path.read_bytes()
    state = S.snapshot(vm)
    child = """from pathlib import Path
import os,sys
from nte_gear_optimizer_app import comparison_storage as S
from nte_gear_optimizer_app.viewmodel import ComparisonViewModel
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
vm=ComparisonViewModel(load_extended_catalog());store=S.ComparisonStore(Path(sys.argv[1]),vm.catalog,'SYNTHETIC').load()
S.restore(vm,store.current['state']);vm.ark_level='79'
real=S.os.replace
def interrupted(source,target):
    if Path(target)==store.path:os._exit(73)
    return real(source,target)
S.os.replace=interrupted
store.save_named(vm,'Synthetic interrupted')
"""
    env = dict(os.environ, PYTHONPATH=str(Path(__file__).parents[1] / 'src'))
    result = subprocess.run(
        [sys.executable, '-c', child, str(tmp_path)], env=env, timeout=30
    )
    assert result.returncode == 73 and store.path.read_bytes() == before
    reopened = S.ComparisonStore(tmp_path, vm.catalog, 'SYNTHETIC').load()
    S.restore(vm, reopened.current['state'])
    assert S.snapshot(vm) == state and reopened.records == store.records
