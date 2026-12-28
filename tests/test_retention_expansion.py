"""D01 load/save stress, assignment context, cache failure and display wording."""

from copy import deepcopy
from pathlib import Path
import json, uuid
import pytest
from nte_gear_optimizer_app import inventory_codec as I
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.inventory_draft import new_record, fact, summary
from nte_gear_optimizer_app import comparison_storage as S
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
from nte_gear_optimizer_app.presentation_messages import human_message

F = Path(__file__).parent / 'fixtures/inventory_2c2/inventory_examples'


def test_unknown_assignment_character_survives_multiple_commits(tmp_path):
    old = load_extended_catalog()
    new = deepcopy(old)
    new['PayloadSHA256'] = 'D' * 64
    new['Characters'].append(
        {'CharacterID': 'SYNTHETIC_LATER_CHARACTER', 'CharacterName': 'Synthetic later'}
    )
    item = json.loads((F / '01_module.json').read_bytes())['records'][0]
    assigned = new_record('ASSIGNMENT', new)
    assigned['character_id'] = fact('SYNTHETIC_LATER_CHARACTER')
    assigned['item_id'] = item['id']
    assigned = S.seal(assigned)
    InventoryStore(tmp_path, new, 'new').commit(records=[item, assigned])
    store = InventoryStore(tmp_path, old, '2D4 missing character').load()
    assert store.held == [assigned] and store.records == [item]
    store.archive(item['id'])
    store.restore(item['id'])
    store.commit()
    assert InventoryStore(tmp_path, old, 'old').load().held == [assigned]
    later = InventoryStore(tmp_path, new, 'later').load()
    assert assigned in later.records and not later.held


def test_two_thousand_with_one_hundred_unknown_remain_usable(tmp_path, monkeypatch):
    old = load_extended_catalog()
    new = deepcopy(old)
    new['PayloadSHA256'] = 'E' * 64
    old_e = deepcopy(I.evidence())
    new_e = deepcopy(old_e)
    ark = deepcopy(new['Arks'][0])
    ark['ArkID'] = 'SYNTHETIC_LATER_ARK'
    new['Arks'].append(ark)
    evidence = deepcopy(new_e['current_arks'][0])
    evidence['ArkID'] = ark['ArkID']
    new_e['current_arks'].append(evidence)
    module = json.loads((F / '01_module.json').read_bytes())['records'][0]
    later = json.loads((F / '03_ark.json').read_bytes())['records'][0]
    later['ark_id']['value'] = ark['ArkID']
    rows = []
    for i in range(2000):
        value = deepcopy(later if i < 100 else module)
        value['id'] = str(uuid.UUID(int=i + 1, version=4))
        value['data_stamp'] = S.data_stamp(new)
        rows.append(S.seal(value))
    monkeypatch.setattr(I, 'evidence', lambda: new_e)
    InventoryStore(tmp_path, new, 'new').commit(records=rows)
    monkeypatch.setattr(I, 'evidence', lambda: old_e)
    store = InventoryStore(tmp_path, old, '2D4 missing ID').load()
    assert (
        len(store.held) == 100
        and len(store.records) == 1900
        and store.newer_count() == 100
        and not store.read_only
    )
    kept = S.canonical(store.held)
    store.archive(rows[100]['id'])
    store.restore(rows[100]['id'])
    again = InventoryStore(tmp_path, old, '2D4 missing ID').load()
    assert S.canonical(again.held) == kept
    monkeypatch.setattr(I, 'evidence', lambda: new_e)
    later = InventoryStore(tmp_path, new, 'later').load()
    assert len(later.records) == 2000 and not later.held


def test_optional_cache_write_failure_keeps_records_usable(tmp_path, monkeypatch):
    c = load_extended_catalog()
    older = deepcopy(c)
    older['PayloadSHA256'] = 'F' * 64
    raw = json.loads((F / '01_module.json').read_bytes())['records'][0]
    raw['data_stamp'] = S.data_stamp(older)
    raw = S.seal(raw)
    InventoryStore(tmp_path, older, 'old').commit(records=[raw])

    def fail(*a):
        raise OSError('synthetic denied write')

    monkeypatch.setattr(InventoryStore, '_install_checked_cache', fail)
    store = InventoryStore(tmp_path, c, 'new').load()
    assert store.records == [raw] and not store.read_only
    assert any('Prüf-Cache nicht gespeichert' in n for n in store.notices)


def test_specific_side_stat_hint_and_searchable_names():
    assert (
        human_message('$.substats[2] STAT_DEF: nicht in diesen Vergleich übernehmbar')
        == 'Nebenwert 2 · VER: für diesen Vergleich nicht nötig'
    )
    c = load_extended_catalog()
    ark = json.loads((F / '03_ark.json').read_bytes())['records'][0]
    ark['ark_id'] = fact('ARK_E8_Q')
    assert 'e8=Q#' in summary(ark, c)
    module = json.loads((F / '01_module.json').read_bytes())['records'][0]
    assert 'ANG' in summary(module, c) and 'LP' in summary(module, c)
