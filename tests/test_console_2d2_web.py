"""Shared console persistence integration without starting any UI."""

from copy import deepcopy
import json
from test_web_storage import store, persist
from nte_gear_optimizer_app import console_plans as C
from nte_gear_optimizer_app import console_transfer as T
from test_console_plans import F


def test_baseline_guard_payload_roundtrip_and_plan_references(tmp_path):
    s = store(tmp_path / 'web')
    s.hydrate({})
    s.operation({'op': 'store_console_new'})
    current = s.console.current()
    s.operation({'op': 'store_console_character', 'id': 'AKANE'})
    record = json.loads(F.read_bytes())['records'][0]
    s.inventory.commit(records=[record])
    places = C.possible_places(
        s.console.current(), record['id'], record['native_shape_id']['value']
    )
    assert places
    s.operation(
        {
            'op': 'store_console_drop',
            'id': record['id'],
            'row': places[0][0],
            'column': places[0][1],
        }
    )
    assert s.refs(record['id']) == ['Konsole: ' + current['name']]
    durable = {}
    first = persist(s, durable)
    assert 'expected' not in first  # 2D-3 CAS revision stays at the IndexedDB boundary.
    original = deepcopy(durable)
    s.operation({'op': 'store_console_rename', 'name': 'Künstlicher Plan Äß'})
    changed = s.stage()
    assert 'expected' not in changed  # Never send the complete inventory on a rename.
    assert changed['files']['console_plans.json'] != original['console_plans.json']
    assert not hasattr(s, 'baseline_texts')
    assert s.baseline == {n: s.hashes({n: value})[n] for n, value in original.items()}
    durable.update(changed['files'])
    s.ack(changed['token'])
    native = C.ConsolePlanStore(tmp_path / 'native')
    T.import_plans(
        native, s.operation({'op': 'store_console_export'})['files'][0].encode()
    )
    assert (
        T.export_plans(native)[0].decode()
        == s.operation({'op': 'store_console_export'})['files'][0]
    )
    other = store(tmp_path / 'reload')
    other.hydrate(durable)
    assert other.console.current()['name'] == 'Künstlicher Plan Äß'
    other.operation({'op': 'store_console_select', 'id': record['id']})
    assert other.console.selected == record['id']
    other.operation({'op': 'store_console_new'})
    assert other.console.selected is None


def test_corrupt_console_never_blocks_other_stores(tmp_path):
    s = store(tmp_path)
    s.hydrate({'console_plans.json': '{broken'})
    assert s.console.store.read_only and s.console.store.notices
    assert not s.inventory.read_only
    s.operation({'op': 'store_named', 'name': 'Vergleich bleibt möglich'})
    assert s.comparisons.records
    assert s.operation({'op': 'store_console_state'})['plan'] is None


def test_research_character_alias_display_does_not_rewrite_plan(tmp_path):
    s = store(tmp_path)
    s.hydrate({})
    plan = C.new_plan('CHAR_AKANE_RIN', 'Alias')
    s.console.store.put(plan)
    shown = s.operation({'op': 'store_console_state'})
    assert shown['character_known'] and shown['character_choice_id'] == 'AKANE'
    assert shown['plan']['character_id'] == 'CHAR_AKANE_RIN'
    assert s.console.current() == plan
