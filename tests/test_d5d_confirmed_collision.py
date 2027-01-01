"""D01 confirmed-name replacement must preserve the active draft provenance."""

from copy import deepcopy
from pathlib import Path
import json
import pytest
from test_web_storage import store
from nte_gear_optimizer_app import comparison_storage as S
from nte_gear_optimizer_app.inventory_draft import new_record


def prepared(folder):
    web = store(folder)
    web.hydrate({})
    web.vm.choose_character('AKANE')
    web.autosave(edited=True)
    old_stamp = json.loads(
        (
            Path(__file__).parent
            / 'fixtures/inventory_2c2/inventory_examples/01_module.json'
        ).read_bytes()
    )['records'][0]['data_stamp']
    old = deepcopy(web.comparisons.current)
    old['data_stamp'] = old_stamp
    web.comparisons.commit(current=S.seal(old), replace_current=True)
    named = web.comparisons.save_named(web.vm, 'Synthetic existing target')
    web.comparisons.adopt_current_data_stamp(confirmed=True)
    item = new_record('MODULE', web.vm.catalog)
    web.inventory.put(item)
    web.operation({'op': 'store_take', 'id': item['id'], 'slot': 'y'})
    web.vm.ark_level = '80'
    web.autosave(edited=True)
    return web, named


def test_unconfirmed_collision_changes_neither_current_nor_named(tmp_path):
    web, _ = prepared(tmp_path)
    before = web.comparisons.path.read_bytes()
    state = S.snapshot(web.vm)
    with pytest.raises(S.StorageError):
        web.operation({'op': 'store_named', 'name': 'Synthetic existing target'})
    assert web.comparisons.path.read_bytes() == before and S.snapshot(web.vm) == state


def test_confirmed_collision_uses_current_stamp_and_reference_and_exports_equally(
    tmp_path,
):
    web, previous = prepared(tmp_path / 'web')
    current = deepcopy(web.comparisons.current)
    saved = web.operation(
        {'op': 'store_named', 'name': 'Synthetic existing target', 'confirmed': True}
    )
    assert saved['id'] == previous['id'] and saved['state'] == current['state']
    assert (
        saved['data_stamp'] == current['data_stamp']
        and saved['inventory_refs'] == current['inventory_refs']
    )
    native = S.ComparisonStore(
        tmp_path / 'native', web.vm.catalog, web.comparisons.app_version
    )
    native.records = deepcopy(web.comparisons.records)
    assert native.export() == web.operation(
        {'op': 'store_export', 'type': 'comparisons'}
    )['files'][0].encode('utf-8')


def test_failed_confirmed_collision_keeps_all_durable_and_memory_state(
    tmp_path, monkeypatch
):
    web, _ = prepared(tmp_path)
    before = web.comparisons.path.read_bytes()
    records = deepcopy(web.comparisons.records)
    current = deepcopy(web.comparisons.current)
    state = S.snapshot(web.vm)

    def failed(*args, **kwargs):
        raise OSError('synthetic confirmed overwrite write failure')

    monkeypatch.setattr(S, 'atomic_write', failed)
    with pytest.raises(OSError):
        web.operation(
            {
                'op': 'store_named',
                'name': 'Synthetic existing target',
                'confirmed': True,
            }
        )
    assert (
        web.comparisons.path.read_bytes() == before
        and web.comparisons.records == records
        and web.comparisons.current == current
        and S.snapshot(web.vm) == state
    )


def test_no_active_draft_retains_existing_origin_for_programmatic_api(tmp_path):
    web, named = prepared(tmp_path)
    existing = deepcopy(web.comparisons.records[0])
    web.comparisons.current = None
    saved = web.comparisons.save_named(web.vm, existing['name'], overwrite=True)
    assert saved['id'] == named['id'] and saved['data_stamp'] == existing['data_stamp']
    assert saved.get('inventory_refs', {}) == existing.get('inventory_refs', {})
