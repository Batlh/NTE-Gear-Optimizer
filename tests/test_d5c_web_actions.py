"""The Worker uses the same explicit reset as the native app."""

from copy import deepcopy

from test_web_storage import store, persist
from nte_gear_optimizer_app.comparison_storage import data_stamp, snapshot


def test_new_action_aborted_indexeddb_commit_restores_last_complete_origin(tmp_path):
    web = store(tmp_path / 'first')
    web.hydrate({})
    web.vm.choose_character('AKANE')
    web.vm.ark_level = '80'
    web.autosave(edited=True)
    web.operation({'op': 'store_named', 'name': 'Synthetic saved'})
    durable = {}
    persist(web, durable)
    records = deepcopy(web.comparisons.records)
    assert web.operation({'op': 'store_new_check'}) == {'needs_confirmation': False}
    web.vm.ark_level = '79'
    assert web.operation({'op': 'store_new_check'}) == {'needs_confirmation': True}
    web.operation({'op': 'store_new_comparison'})
    assert web.vm.character_id is None and web.vm.ark_level == ''
    assert web.comparisons.current['data_stamp'] == data_stamp(web.vm.catalog)
    # Stage but do not acknowledge: simulate closing the tab / aborted transaction.
    pending = web.stage()
    assert pending is not None
    reopened = store(tmp_path / 'reopened')
    reopened.hydrate(durable)
    assert reopened.vm.character_id == 'AKANE' and reopened.vm.ark_level == '80'
    assert reopened.comparisons.records == records
    # A successful transaction then reopens the fresh comparison, retaining names.
    persist(web, durable)
    final = store(tmp_path / 'final')
    final.hydrate(durable)
    assert snapshot(final.vm) == snapshot(web.vm)
    assert final.comparisons.records == records
