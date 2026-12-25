from copy import deepcopy
import json
import pytest
from nte_gear_optimizer_app import console_plans as C
from nte_gear_optimizer_app import console_transfer as T
from test_console_plans import item


def store(tmp_path, count=0):
    result = C.ConsolePlanStore(tmp_path)
    result.plans = [dict(C.new_plan('AKANE'), id=f'old-{i}') for i in range(count)]
    if count:
        result.current_id = result.plans[0]['id']
        result.save()
    return result


def test_native_format_byte_equality_current_plan_and_noop(tmp_path):
    a = store(tmp_path / 'a', 1)
    p = C.new_plan('UNKNOWN_CHARACTER', 'Künstlicher Plan Äß')
    p['mask_id'] = 'CONSOLE_MASK_TYPE_1'
    assert C.set_piece(p, item(), 1, 1) is None
    before_current = a.current_id
    result = T.import_plans(a, T.encode([p]))
    assert result['counts']['ACCEPTED'] == 1
    assert a.current_id == before_current
    first = T.export_plans(a)
    assert json.loads(first[0])['current_id'] is None
    b = store(tmp_path / 'b')
    T.import_plans(b, first[0])
    assert T.export_plans(b) == first
    before = a.path.read_bytes()
    mtime = a.path.stat().st_mtime_ns
    assert not T.import_plans(a, T.encode([p]))['changed']
    assert a.path.read_bytes() == before and a.path.stat().st_mtime_ns == mtime
    assert C.ConsolePlanStore(tmp_path / 'b').load().plans == b.plans
    summary = C.plan_summary(p, [])
    assert summary['notes']


def test_duplicate_ids_same_and_changed_copy_without_overwrite(tmp_path):
    a = store(tmp_path, 1)
    old = deepcopy(a.plans[0])
    changed = deepcopy(old)
    changed['name'] = 'Changed'
    data = T.import_plans(a, T.encode([old, changed, changed]))
    assert data['counts'] == {'ACCEPTED': 0, 'COPIED': 2, 'SKIPPED': 1, 'REJECTED': 0}
    assert a.plans[0] == old
    assert len({p['id'] for p in a.plans}) == 3
    assert all(p['name'].endswith(' (Kopie)') for p in a.plans[1:])


def test_partial_invalid_and_geometry_not_gated_modified(tmp_path):
    a = store(tmp_path)
    p = C.new_plan('NO_SUCH_CHARACTER')
    p['mask_id'] = 'CONSOLE_MASK_TYPE_1'
    C.set_piece(p, item(), 1, 1)
    p['placements'][0]['row'] = 1
    p['placements'][0]['column'] = 3
    bad = deepcopy(p)
    bad['name'] = ''
    body = json.loads(T.encode([p, bad]))
    body['checksum'] = 'wrong'
    result = T.import_plans(a, json.dumps(body).encode())
    assert (
        result['modified']
        and result['counts']['ACCEPTED'] == 1
        and result['counts']['REJECTED'] == 1
    )
    assert C.plan_summary(a.plans[0], [])['layout_issue'] is not None


@pytest.mark.parametrize('count,accepted', [(999, False), (998, True)])
def test_total_cap_atomic(tmp_path, count, accepted):
    a = store(tmp_path, count)
    before = a.path.read_bytes()
    incoming = [C.new_plan(), C.new_plan()]
    if accepted:
        assert T.import_plans(a, T.encode(incoming))['changed']
        assert len(a.plans) == 1000
    else:
        with pytest.raises(ValueError, match='1.000'):
            T.import_plans(a, T.encode(incoming))
        assert a.path.read_bytes() == before and len(a.plans) == count


def test_file_limits_export_split_and_manual_creation_unlimited(tmp_path):
    a = store(tmp_path, 1001)
    before = a.path.read_bytes()
    parts = T.export_plans(a)
    assert len(parts) == 2 and len(json.loads(parts[0])['plans']) == 1000
    with pytest.raises(ValueError, match='1.000'):
        T.import_plans(a, T.encode(a.plans))
    with pytest.raises(ValueError, match='5 MiB'):
        T.import_plans(a, b' ' * (T.MAX_BYTES + 1))
    with pytest.raises(ValueError, match='tief'):
        T.import_plans(a, b'[' * 21 + b'0' + b']' * 21)
    assert a.path.read_bytes() == before
    a.put(C.new_plan())
    assert len(a.plans) == 1002


@pytest.mark.parametrize(
    'kind,version,match',
    [
        ('NTE_INVENTORY', 1, 'Inventar'),
        ('NTE_COMPARISONS', 3, 'Vergleiche'),
        ('NTE_CONSOLE_PLANS', 2, 'aktualisieren'),
    ],
)
def test_wrong_type_and_future_version(tmp_path, kind, version, match):
    a = store(tmp_path, 1)
    before = a.path.read_bytes()
    doc = json.loads(T.encode([]))
    doc['content_type'] = kind
    doc['format_version'] = version
    with pytest.raises(ValueError, match=match):
        T.import_plans(a, json.dumps(doc).encode())
    assert a.path.read_bytes() == before


def test_failure_rolls_memory_back_and_current_stays(tmp_path, monkeypatch):
    a = store(tmp_path, 1)
    before = deepcopy(a.plans)
    current = a.current_id

    def fail():
        raise OSError('disk full')

    monkeypatch.setattr(a, 'save', fail)
    with pytest.raises(OSError):
        T.import_plans(a, T.encode([C.new_plan()]))
    assert a.plans == before and a.current_id == current


def test_import_missing_changed_unknown_keeps_current_values(tmp_path):
    from decimal import Decimal
    from nte_gear_optimizer_app.inventory_draft import fact

    a = store(tmp_path)
    record = item()
    plan = C.new_plan('AKANE')
    assert C.set_piece(plan, record, 2, 1) is None
    plan['character_id'] = 'UNKNOWN_IMPORTED_CHARACTER'
    result = T.import_plans(a, T.encode([plan]))
    assert result['counts']['ACCEPTED'] == 1
    imported = a.plans[0]
    assert C.character_geometry(imported['character_id']) is None
    missing = C.plan_summary(imported, [])
    assert missing['notes'][0]['status'] == 'Stück entfernt'
    assert len(imported['placements']) == 1
    changed = deepcopy(record)
    changed['checksum'] = 'changed-after-plan-export'
    changed['enhancement_level'] = fact(0)
    changed['main_stats']['STAT_ATK']['value'] = fact('321.25')
    actual = C.plan_summary(imported, [changed])
    assert actual['notes'][0]['status'].startswith('Werte geändert')
    attack = next(
        r
        for r in actual['totals']
        if r['stat_id'] == 'STAT_ATK' and r['unit'] == 'FLAT'
    )
    assert Decimal(attack['value']) == Decimal('321.25')
    assert imported == plan


def test_import_overlap_and_blocked_cells_are_preserved_with_warning(tmp_path):
    for kind in ['overlap', 'blocked']:
        a = store(tmp_path / kind)
        plan = C.new_plan('AKANE')
        assert C.set_piece(plan, item(), 2, 1) is None
        if kind == 'overlap':
            plan['placements'].append(
                dict(plan['placements'][0], item_id='second-piece')
            )
        else:
            plan['placements'][0]['row'] = 1
            plan['placements'][0]['column'] = 5
        result = T.import_plans(a, T.encode([plan]))
        assert result['counts']['ACCEPTED'] == 1
        assert a.plans[0] == plan
        assert C.plan_summary(a.plans[0], [])['layout_issue'] is not None
