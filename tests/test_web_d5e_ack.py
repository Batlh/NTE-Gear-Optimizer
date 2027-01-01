"""Durable browser acknowledgement, using the unchanged native codec."""

from copy import deepcopy
import json
import pytest
from test_web_storage import store, persist
from nte_gear_optimizer_app import comparison_storage as S


@pytest.mark.parametrize('operation', ['store_named', 'store_new_comparison'])
def test_rejected_browser_write_preserves_draft_named_and_memfs(tmp_path, operation):
    s = store(tmp_path)
    s.hydrate({})
    s.vm.choose_character('AKANE')
    s.vm.ark_level = '80'
    s.vm.step = 2
    s.autosave(edited=True)
    durable = {}
    persist(s, durable)
    state = S.snapshot(s.vm)
    before = deepcopy(s.comparisons.records)
    files = dict(s.raw_files())
    s.operation({'op': operation, 'name': 'Synthetic draft'})
    pending = s.stage()
    assert pending
    s.reject_comparison(pending['token'])
    assert S.snapshot(s.vm) == state
    assert s.comparisons.records == before
    assert s.raw_files() == files == durable
    assert s.operation({'op': 'store_new_check'})['needs_confirmation']
    assert s.operation({'op': 'store_new_notice'})['notice'] == ''
    assert s.stage() is None


def test_acknowledged_name_survives_rejected_new_comparison(tmp_path):
    s = store(tmp_path)
    s.hydrate({})
    s.vm.choose_character('AKANE')
    s.autosave(edited=True)
    durable = {}
    persist(s, durable)
    saved = s.operation({'op': 'store_named', 'name': 'Synthetic confirmed'})
    persist(s, durable)
    s.operation({'op': 'store_new_comparison'})
    pending = s.stage()
    s.reject_comparison(pending['token'])
    assert s.comparisons.records == [saved]
    assert s.vm.character_id == 'AKANE'
    assert s.raw_files() == durable
    assert not s.operation({'op': 'store_new_check'})['needs_confirmation']


def test_failed_overwrite_restores_old_record_and_same_id_retry(tmp_path):
    s = store(tmp_path)
    s.hydrate({})
    s.vm.choose_character('AKANE')
    s.autosave(edited=True)
    durable = {}
    persist(s, durable)
    old = s.operation({'op': 'store_named', 'name': 'Synthetic name'})
    persist(s, durable)
    s.vm.ark_level = '80'
    s.autosave(edited=True)
    persist(s, durable)
    current = S.snapshot(s.vm)
    s.operation({'op': 'store_named', 'name': 'Synthetic name', 'confirmed': True})
    pending = s.stage()
    s.reject_comparison(pending['token'])
    assert s.comparisons.records == [old] and S.snapshot(s.vm) == current
    assert s.raw_files() == durable
    newer = s.operation(
        {'op': 'store_named', 'name': 'Synthetic name', 'confirmed': True}
    )
    persist(s, durable)
    assert newer['id'] == old['id'] and newer['state']['ark_level'] == '80'


def test_recovery_export_keeps_origin_and_native_roundtrip_without_commit(tmp_path):
    s = store(tmp_path)
    s.hydrate({})
    s.vm.choose_character('AKANE')
    s.autosave(edited=True)
    durable = {}
    persist(s, durable)
    s.comparisons.current['data_stamp']['package_id'] = 'SYNTHETIC_OLD_STAMP'
    origin = deepcopy(s.comparisons.current['data_stamp'])
    s.operation({'op': 'store_named', 'name': 'Synthetic recovery'})
    pending = s.stage()
    s.reject_comparison(pending['token'])
    raw = s.operation({'op': 'store_recovery_export', 'name': 'Synthetic recovery'})[
        'files'
    ][0]
    assert s.raw_files() == durable
    doc = json.loads(raw)
    record = doc['records'][0]
    assert record['data_stamp'] == origin
    assert record['state'] == S.snapshot(s.vm)
    target = S.ComparisonStore(tmp_path / 'native', s.vm.catalog, s.version)
    imported = target.import_file(raw.encode('utf-8'))
    assert not imported['rejected'] and target.records[0]['state'] == record['state']
    assert target.records[0]['data_stamp'] == origin


def test_local_new_does_not_change_raw_files_or_named_records(tmp_path):
    s = store(tmp_path)
    s.hydrate({})
    s.vm.choose_character('AKANE')
    s.autosave(edited=True)
    durable = {}
    persist(s, durable)
    s.operation({'op': 'store_named', 'name': 'Synthetic confirmed'})
    persist(s, durable)
    named = deepcopy(s.comparisons.records)
    s.operation({'op': 'store_new_local'})
    assert s.vm.character_id is None and s.comparisons.current is None
    assert s.comparisons.records == named and s.raw_files() == durable


def test_failed_reset_preserves_visible_result(tmp_path):
    s = store(tmp_path)
    s.hydrate({})
    s.vm.choose_character('AKANE')
    s.vm.set_override('ProfileType', 'DAMAGE')
    s.vm.set_override('ScalingStat', 'ANG')
    s.vm.step = 3
    s.vm.calculate()
    result = deepcopy(s.vm.last_result)
    assert result is not None
    s.autosave(edited=True)
    durable = {}
    persist(s, durable)
    s.operation({'op': 'store_new_comparison'})
    pending = s.stage()
    s.reject_comparison(pending['token'])
    assert s.vm.last_result == result
    assert s.raw_files() == durable


@pytest.mark.parametrize('operation', ['store_rename', 'store_delete_named'])
def test_other_named_mutations_cannot_leave_unconfirmed_phantom_names(
    tmp_path, operation
):
    s = store(tmp_path)
    s.hydrate({})
    s.vm.choose_character('AKANE')
    s.autosave(edited=True)
    durable = {}
    persist(s, durable)
    record = s.operation({'op': 'store_named', 'name': 'Synthetic confirmed'})
    persist(s, durable)
    before = deepcopy(s.comparisons.records)
    s.operation({'op': operation, 'id': record['id'], 'name': 'Synthetic unconfirmed'})
    pending = s.stage()
    assert pending['comparison_transaction'] is True
    s.reject_comparison(pending['token'])
    assert s.comparisons.records == before and s.raw_files() == durable


def test_failed_named_command_preserves_already_unsaved_working_draft(tmp_path):
    s = store(tmp_path)
    s.hydrate({})
    durable = {}
    s.vm.choose_character('AKANE')
    s.autosave(edited=True)
    persist(s, durable)
    s.vm.ark_level = '80'
    s.autosave(edited=True)
    state = S.snapshot(s.vm)
    working = s.raw_files()
    old_durable = deepcopy(durable)
    s.operation({'op': 'store_named', 'name': 'Synthetic unsaved working draft'})
    pending = s.stage()
    s.reject_comparison(pending['token'])
    assert S.snapshot(s.vm) == state and s.raw_files() == working
    assert durable == old_durable and not s.comparisons.records
