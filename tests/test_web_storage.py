"""The web changes only persistence I/O; native codecs remain the oracle."""

import importlib.util
from pathlib import Path
from copy import deepcopy
import pytest
from nte_gear_optimizer_app import comparison_storage as S
from nte_gear_optimizer_app.inventory_draft import new_record
from nte_gear_optimizer_app.viewmodel import ComparisonViewModel
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog

spec = importlib.util.spec_from_file_location(
    'web_storage_adapter', Path(__file__).parents[1] / 'web/storage_adapter.py'
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def store(path):
    return module.WebStorage(
        ComparisonViewModel(load_extended_catalog()), path, 'same-app-version'
    )


def persist(s, durable):
    staged = s.stage()
    if staged:
        for name in staged['removed']:
            durable.pop(name, None)
        durable.update(staged['files'])
        s.ack(staged['token'])
    return staged


def test_autosave_unknowns_reload_and_native_export_equal(tmp_path):
    s = store(tmp_path / 'first')
    s.hydrate({})
    s.vm.current['ScaleDirect'] = '1,5'
    s.vm.item_y['ScaleDirect'] = None
    s.vm.step = 2
    s.autosave(edited=True)
    named = s.operation({'op': 'store_named', 'name': 'Überprüfung – ü ß 🥝'})
    durable = {}
    persist(s, durable)
    second = store(tmp_path / 'second')
    second.hydrate(durable)
    assert second.vm.current['ScaleDirect'] == '1.5'
    assert second.vm.item_y['ScaleDirect'] is None
    assert second.vm.step == 2
    assert second.comparisons.records[0]['name'] == named['name']
    native = S.ComparisonStore(
        tmp_path / 'native', second.vm.catalog, 'same-app-version'
    )
    native.records = deepcopy(second.comparisons.records)
    actual = second.operation({'op': 'store_export', 'type': 'comparisons'})['files'][
        0
    ].encode('utf-8')
    assert actual == native.export()
    assert second.stage() is None


def test_aborted_durable_write_does_not_promote_half_state(tmp_path):
    s = store(tmp_path / 'first')
    s.hydrate({})
    s.vm.current['ScaleDirect'] = '100'
    s.autosave(edited=True)
    durable = {}
    persist(s, durable)
    s.vm.current['ScaleDirect'] = '200'
    s.autosave(edited=True)
    pending = s.stage()
    assert pending
    # Browser transaction abort: no file copied and no ACK; persisted state remains100.
    reopened = store(tmp_path / 'after_abort')
    reopened.hydrate(durable)
    assert reopened.vm.current['ScaleDirect'] == '100'
    # A subsequent successful operation still includes all not-yet-durable changes.
    assert s.stage()['files']
    with pytest.raises(S.StorageError):
        s.ack('not-this-operation')


def test_inventory_archive_reference_values_survive_and_explicit_deletion(tmp_path):
    s = store(tmp_path)
    s.hydrate({})
    item = new_record('MODULE', s.vm.catalog)
    s.inventory.put(item)
    s.vm.set_override('ProfileType', 'DAMAGE')
    s.vm.set_override('ScalingStat', 'ANG')
    original = deepcopy(s.vm.current)
    s.operation({'op': 'store_take', 'id': item['id'], 'slot': 'y'})
    assert s.vm.current == original
    refs = s.comparisons.current['inventory_refs']['y']
    assert refs['item_id'] == item['id']
    before = deepcopy(s.vm.item_y)
    s.operation({'op': 'store_archive', 'id': item['id']})
    assert s.vm.item_y == before
    assert s.status()['references']['y'] == 'Stück entfernt'
    with pytest.raises(S.StorageError):
        s.operation(
            {
                'op': 'store_hard_delete',
                'id': item['id'],
                'confirmed': True,
                'references': [],
            }
        )
    s.operation({'op': 'store_restore', 'id': item['id']})
    assert item['id'] not in s.inventory.archived
    actual = s.operation({'op': 'store_export', 'type': 'inventory'})['files']
    assert [v.encode('utf-8') for v in actual] == s.inventory.export()


@pytest.mark.parametrize(
    'bad', ['../adapter.py', '/work/adapter.py', 'folder\\evil.json']
)
def test_storage_paths_never_escape_private_vfs(tmp_path, bad):
    s = store(tmp_path)
    s.hydrate({bad: '{}'})
    assert s.storage_notices
    assert s.raw_files() == {}
    s.vm.set_override('ProfileType', 'DAMAGE')
    s.vm.set_override('ScalingStat', 'ANG')
    assert 'ScaleDirect' in s.vm.fields()
    assert s.vm.calculate()[
        'engine'
    ]  # Usable, with ordinary missing-input diagnostics.


def test_comparison_delta_never_removes_inventory_files(tmp_path):
    s = store(tmp_path)
    s.hydrate({})
    s.inventory.put(new_record('MODULE', s.vm.catalog))
    durable = {}
    persist(s, durable)
    old_inventory = {n: v for n, v in durable.items() if n.startswith('inventory/')}
    s.vm.current['ScaleDirect'] = '200'
    s.autosave(edited=True)
    changes = s.stage(scope='comparisons')
    assert changes and not any(n.startswith('inventory/') for n in changes['files'])
    assert not any(n.startswith('inventory/') for n in changes['removed'])
    durable.update(changes['files'])
    s.ack(changes['token'])
    assert {
        n: v for n, v in durable.items() if n.startswith('inventory/')
    } == old_inventory


def test_2d5_language_changes_neither_export_bytes_nor_saved_ids(tmp_path, monkeypatch):
    from nte_gear_optimizer_app import game_names
    from nte_gear_optimizer_app.console_transfer import export_plans
    from nte_gear_optimizer_app import console_plans as C
    from nte_gear_optimizer_app.inventory_canonical import seal

    monkeypatch.setattr(game_names, '_language', 'de')
    synthetic = [
        {
            'ObjectKind': 'ARK',
            'ObjectID': 'SYNTHETIC_ARK',
            'Language': lang,
            'DisplayName': name,
        }
        for lang, name in [
            ('de', 'Künstlicher Testname'),
            ('en', 'Synthetic Test Name'),
        ]
    ]
    monkeypatch.setattr(game_names, 'bundled_names', lambda: synthetic)
    monkeypatch.setattr(module, 'bundled_names', lambda: synthetic)
    s = store(tmp_path / 'first')
    s.hydrate({})
    s.vm.choose_character('ADLER')
    saved = s.comparisons.save_named(s.vm, 'Language-independent comparison')
    piece = seal(new_record('MODULE', s.vm.catalog))
    s.inventory.commit(records=[piece])
    s.console.store.plans = [C.new_plan('ADLER')]
    s.console.store.current_id = s.console.store.plans[0]['id']
    s.console.store.save()
    s.operation({'op': 'store_game_names', 'language': 'de'})
    before = (
        s.comparisons.export(),
        s.inventory.export(),
        export_plans(s.console.store),
    )
    s.operation({'op': 'store_game_names', 'language': 'en'})
    after = (
        s.comparisons.export(),
        s.inventory.export(),
        export_plans(s.console.store),
    )
    assert before == after
    durable = {}
    persist(s, durable)
    restored = store(tmp_path / 'restored')
    restored.hydrate(durable)
    assert restored.comparisons.game_names_language == 'en'
    assert restored.comparisons.records[0]['id'] == saved['id']
    assert restored.inventory.records[0]['id'] == piece['id']
