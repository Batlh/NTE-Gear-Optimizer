from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path
import pytest
from nte_gear_optimizer.validation.scoped import layout
from nte_gear_optimizer_app import console_plans as C
from nte_gear_optimizer_app.inventory_draft import fact

F = Path(__file__).parent / 'fixtures/inventory_2c2/inventory_examples/01_module.json'


def item(identifier='one', shape='SHAPE_VERTICAL_2'):
    r = json.loads(F.read_bytes())['records'][0]
    r['id'] = identifier
    r['native_shape_id'] = fact(shape)
    return r


def test_approved_characters_fixed_shapes_alias_and_empty_not_match():
    from nte_gear_optimizer_app.catalog import load_catalog

    expected = load_catalog()['DataPresentation']['ExpectedCounts']
    assert len(C.geometry()['characters']) == expected['konsolen']
    assert (
        len(C.geometry()['shapes']) == 12
    )  # Frozen N5D shapes, not a current patch count.
    assert C.character_geometry('AKANE') == C.character_geometry('CHAR_AKANE_RIN')
    assert C.character_geometry(None) is None and C.character_geometry('') is None
    for r in C.geometry()['characters']:
        assert len(C.usable(r['mask_id'])) == 20
        assert C.new_plan(r['character_id'])['mask_id'] == r['mask_id']
    assert (1, 3) not in C.usable('CONSOLE_MASK_TYPE_1') and (3, 1) in C.usable(
        'CONSOLE_MASK_TYPE_1'
    )
    assert (1, 5) not in C.usable('CONSOLE_MASK_TYPE_2') and (5, 1) in C.usable(
        'CONSOLE_MASK_TYPE_2'
    )


@pytest.mark.parametrize('mask', list(C.geometry()['masks']))
@pytest.mark.parametrize('shape', list(C.geometry()['shapes']))
def test_all_25_positions_match_unchanged_core(mask, shape):
    p = C.new_plan()
    p['mask_id'] = mask
    for row in range(1, 6):
        for col in range(1, 6):
            expected = layout(
                ['one'], [{'cells': C.occupied(shape, row, col)}], C.usable(mask)
            )
            assert (C.candidate_issue(p, 'one', shape, row, col) is None) == (
                expected is None
            )


def test_ten_dominoes_fill_type2_eleventh_rejected_and_same_id_moves():
    p = C.new_plan('AKANE')
    records = [item(str(n)) for n in range(10)]
    for index, r in enumerate(records):
        assert C.set_piece(p, r, 2 if index < 5 else 4, index % 5 + 1) is None
    result = C.plan_summary(p, records)
    assert (
        result['occupied'] == 20
        and result['layout_issue'] is None
        and result['types']['II'] == 10
    )
    assert C.set_piece(p, item('extra'), 2, 1) == 'Höchstens 10 Module'
    assert len(p['placements']) == 10
    C.remove_piece(p, '0')
    assert C.set_piece(p, records[0], 2, 1) is None
    assert C.set_piece(p, records[0], 2, 1) is None and len(p['placements']) == 10


def test_rejected_drop_and_cancel_do_not_change_plan():
    p = C.new_plan('AKANE')
    r = item()
    assert C.set_piece(p, r, 2, 1) is None
    old = deepcopy(p)
    assert C.set_piece(p, r, 1, 1) == 'Feld gesperrt' and p == old
    assert C.set_piece(p, r, 5, 1) == 'außerhalb' and p == old
    assert C.set_piece(p, item('two'), 2, 1) == 'Feld belegt' and p == old


def test_wrong_or_missing_character_never_blocks_manual_mask_override():
    p = C.new_plan('NOT_IN_CATALOG')
    assert p['mask_id'] is None
    p['mask_id'] = 'CONSOLE_MASK_TYPE_2'
    assert C.set_piece(p, item(), 2, 1) is None
    p['mask_id'] = 'CONSOLE_MASK_TYPE_3'
    assert len(p['placements']) == 1
    # Another invalidated placement cannot prevent correcting this item.
    assert C.set_piece(p, item(), 1, 2) is None
    p['mask_id'] = 'CONSOLE_MASK_TYPE_1'
    assert p['character_id'] == 'NOT_IN_CATALOG'


def test_values_forms_archive_delete_restore_and_decimal_units():
    p = C.new_plan('AKANE')
    r = item()
    assert C.set_piece(p, r, 2, 1) is None
    old = deepcopy(r)
    r['checksum'] = 'changed'
    r['main_stats']['STAT_ATK']['value'] = fact('0.1')
    r['substats'][0]['stat_id'] = fact('STAT_ATK')
    r['substats'][0]['unit'] = fact('FLAT')
    r['substats'][0]['value'] = fact('0.2')
    r['substats'][1]['stat_id'] = fact('STAT_ATK')
    r['substats'][1]['unit'] = fact('PERCENT_POINTS')
    r['substats'][1]['value'] = fact('1.5')
    result = C.plan_summary(p, [r])
    totals = {(x['stat_id'], x['unit']): x for x in result['totals']}
    # +20 active fields in the fixture; independent hand sum 0.1+0.2=0.3.
    assert Decimal(totals['STAT_ATK', 'FLAT']['value']) == Decimal('0.3')
    assert Decimal(totals['STAT_ATK', 'PERCENT_POINTS']['value']) == Decimal('1.5')
    assert result['notes'][0]['status'].startswith('Werte geändert')
    assert C.plan_summary(p, [r], {r['id']})['totals'] == []
    assert C.plan_summary(p, [])['notes'][0]['status'] == 'Stück entfernt'
    assert C.plan_summary(p, [old])['totals']
    r['native_shape_id'] = fact('SHAPE_HORIZONTAL_3')
    assert C.plan_summary(p, [r])['notes'][0]['status'].startswith('Form geändert')
    assert p['placements'][0]['shape_id'] == 'SHAPE_VERTICAL_2'


def test_unknown_is_not_zero_locked_substats_not_counted():
    p = C.new_plan('AKANE')
    r = item()
    r['enhancement_level'] = fact(0)
    r['main_stats']['STAT_ATK']['value'] = fact()
    assert C.set_piece(p, r, 2, 1) is None
    result = C.plan_summary(p, [r])
    totals = {(x['stat_id'], x['unit']): x for x in result['totals']}
    assert (
        totals['STAT_ATK', 'FLAT']['missing'] == 1
        and totals['STAT_ATK', 'FLAT']['at_least']
    )
    assert ('STAT_CRIT_RATE', 'PERCENT_POINTS') not in totals
    r['enhancement_level'] = fact()
    r['substats'][0]['stat_id'] = fact()
    assert C.plan_summary(p, [r])['unknown_components'] >= 1


def test_sum_preserves_more_than_decimal_default_precision():
    p = C.new_plan('AKANE')
    r = item()
    r['main_stats']['STAT_ATK']['value'] = fact('0.' + '1' * 80)
    r['substats'][0]['stat_id'] = fact('STAT_ATK')
    r['substats'][0]['unit'] = fact('FLAT')
    r['substats'][0]['value'] = fact('0.' + '2' * 80)
    assert C.set_piece(p, r, 2, 1) is None
    result = next(
        x for x in C.plan_summary(p, [r])['totals'] if x['stat_id'] == 'STAT_ATK'
    )
    assert result['value'] == '0.' + '3' * 80


def test_store_roundtrip_many_plans_copy_rename_and_references(tmp_path):
    store = C.ConsolePlanStore(tmp_path).load()
    p = C.new_plan('AKANE')
    C.set_piece(p, item(), 2, 1)
    before = deepcopy(p)
    store.put(p)
    p['name'] = 'Umbenannt'
    store.put(p)
    clone = deepcopy(p)
    clone['id'] = 'copy'
    clone['name'] = 'Kopie'
    store.put(clone)
    restored = C.ConsolePlanStore(tmp_path).load()
    assert len(restored.plans) == 2 and restored.current_id == 'copy'
    assert restored.references('one') == ['Umbenannt', 'Kopie']
    assert restored.path.with_suffix('.json.bak').exists()
    with pytest.raises(ValueError):
        restored.delete('copy')
    restored.delete('copy', confirmed=True)
    assert restored.current_id == before['id']


def test_corrupt_file_uses_backup_no_other_app_files_touched(tmp_path):
    other = tmp_path / 'comparisons.json'
    other.write_bytes(b'unchanged')
    store = C.ConsolePlanStore(tmp_path)
    p = C.new_plan('AKANE')
    store.put(p)
    p['name'] = 'second'
    store.put(p)
    store.path.write_bytes(b'broken')
    loaded = C.ConsolePlanStore(tmp_path).load()
    assert loaded.plans[0]['name'] == 'Neuer Plan' and not loaded.read_only
    assert other.read_bytes() == b'unchanged'
    store.path.with_suffix('.json.bak').write_bytes(b'broken')
    assert C.ConsolePlanStore(tmp_path).load().read_only


def test_newer_version_not_overwritten_or_downgraded(tmp_path):
    path = tmp_path / 'console_plans.json'
    path.write_text('{"format_version":2}')
    store = C.ConsolePlanStore(tmp_path).load()
    assert store.read_only
    with pytest.raises(ValueError):
        store.put(C.new_plan())
    assert path.read_text() == '{"format_version":2}'


def test_failed_atomic_write_preserves_state_and_original_bytes(tmp_path, monkeypatch):
    store = C.ConsolePlanStore(tmp_path)
    p = C.new_plan()
    store.put(p)
    old = store.path.read_bytes()

    def fail(*_):
        raise OSError('simulated before atomic promotion')

    monkeypatch.setattr(C, 'atomic_write', fail)
    p['name'] = 'not committed'
    with pytest.raises(OSError):
        store.put(p)
    assert store.path.read_bytes() == old and store.plans[0]['name'] == 'Neuer Plan'


def test_layout_invalid_saved_for_explicit_mask_switch_and_ghost_preserved(tmp_path):
    p = C.new_plan('AKANE')
    C.set_piece(p, item(), 4, 1)
    p['mask_id'] = 'CONSOLE_MASK_TYPE_1'
    store = C.ConsolePlanStore(tmp_path)
    store.put(p)
    restored = C.ConsolePlanStore(tmp_path).load().plans[0]
    assert (
        len(restored['placements']) == 1
        and C.plan_summary(restored, [])['layout_issue']
    )


def test_bounded_work_for_2000_rows_and_unrelated_archived_items():
    p = C.new_plan('AKANE')
    rows = [item(str(i)) for i in range(2000)]
    rows[-1]['native_shape_id'] = fact()
    result = C.module_rows(p, rows, {rows[0]['id']})
    assert len(result) == 1999 and result[-1]['record']['id'] == '1999'
    assert all(r['fits'] for r in result[:-1])


def test_recovered_backup_survives_failure_during_next_save(tmp_path, monkeypatch):
    from nte_gear_optimizer_app import comparison_storage as storage

    store = C.ConsolePlanStore(tmp_path)
    p = C.new_plan('AKANE')
    store.put(p)
    p['name'] = 'second'
    store.put(p)
    store.path.write_bytes(b'corrupted main')
    recovered = C.ConsolePlanStore(tmp_path).load()
    assert not recovered.read_only
    real_replace = storage.os.replace

    def fail_main_promotion(source, target):
        if Path(target) == store.path:
            raise OSError('simulated before main promotion')
        return real_replace(source, target)

    monkeypatch.setattr(storage.os, 'replace', fail_main_promotion)
    p['name'] = 'not promoted'
    with pytest.raises(OSError):
        recovered.put(p)
    after = C.ConsolePlanStore(tmp_path).load()
    assert not after.read_only and after.plans[0]['name'] == 'Neuer Plan'


@pytest.mark.parametrize(
    'bad_main',
    [
        '{}',
        '{"format_version":null}',
        '{"format_version":true}',
        '{"format_version":0}',
    ],
)
def test_missing_or_malformed_format_recovers_backup(tmp_path, bad_main):
    store = C.ConsolePlanStore(tmp_path)
    plan = C.new_plan('AKANE')
    store.put(plan)
    plan['name'] = 'second'
    store.put(plan)
    store.path.write_text(bad_main, encoding='utf-8', newline='\n')
    recovered = C.ConsolePlanStore(tmp_path).load()
    assert not recovered.read_only
    assert recovered.plans[0]['name'] == 'Neuer Plan'
