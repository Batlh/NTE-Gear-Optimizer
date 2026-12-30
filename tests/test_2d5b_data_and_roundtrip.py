"""Approved 1.6B compiler, provenance and language-independent persistence."""

from copy import deepcopy
import csv
import json
from pathlib import Path
import pytest
from test_data_update import M, manifest, write_rows

ROOT = Path(__file__).parents[1]
BASE = ROOT / 'tests/fixtures/data_update_2d5_assets'
SOURCE = ROOT / 'data/patch_1_6B_r1/source'
APPROVAL = json.loads((SOURCE.parent / 'approval.json').read_bytes())
ASSETS = ROOT / 'src/nte_gear_optimizer_app/assets'


def public_delivery(tmp_path):
    source = tmp_path / 'source'
    source.mkdir()
    for p in SOURCE.iterdir():
        if p.is_file() and p.name != 'MANIFEST.tsv':
            (source / p.name).write_bytes(p.read_bytes())
    approval = deepcopy(APPROVAL)
    approval['lieferung'] = manifest(source)
    return source, approval


def test_real_132_names_and_reproducible_approved_assets(tmp_path):
    source, approval = public_delivery(tmp_path)
    assert not (source / 'CHANGELOG.md').exists()
    questions, one = M.compile_data(BASE, source, approval)
    q2, two = M.compile_data(BASE, source, approval)
    assert not questions and not q2
    assert one['counts'] == approval['erwartet']
    rows = one['catalog']['Names']
    control = APPROVAL['kontrollwerte']
    assert len(rows) == control['namen']['gesamt']
    assert {
        lang: sum(r['Language'] == lang for r in rows) for lang in ('de', 'en')
    } == {lang: control['namen'][lang] for lang in ('de', 'en')}
    for key, name in M.FILES.items():
        assert M.encoded(one[key]) == M.encoded(two[key])
        shipped = json.loads((ASSETS / name).read_bytes())
        actual = deepcopy(one[key])
        # Only the manifest-dependent payload identity differs in the public build.
        if key == 'catalog':
            assert shipped['PayloadSHA256'] == control['payload_sha256']
            actual['PayloadSHA256'] = shipped['PayloadSHA256']
        elif key == 'evidence':
            assert (
                shipped['package_payload_sha256'].upper() == control['payload_sha256']
            )
            actual['package_payload_sha256'] = shipped['package_payload_sha256']
        assert actual == shipped
        assert M.digest((ASSETS / name).read_bytes()) == control['assets_sha256'][name]


@pytest.mark.parametrize(
    'kind,identifier',
    [
        ('ARK', 'UNKNOWN_SYNTHETIC_ARK'),
        ('SET', 'UNKNOWN_SYNTHETIC_SET'),
        ('ARK', 'SET_CRIMSON_TWIN_BUTTERFLIES'),
        ('SET', 'ARK_RAVENOUS_BLADE'),
    ],
)
def test_unknown_and_wrong_kind_still_require_review(tmp_path, kind, identifier):
    source, approval = public_delivery(tmp_path)
    rows = M.rows((source / 'names.tsv').read_bytes())
    rows[0] = dict(rows[0], ObjectKind=kind, ObjectID=identifier)
    write_rows(source / 'names.tsv', rows)
    approval['lieferung'] = manifest(source)
    questions, _ = M.compile_data(BASE, source, approval)
    assert any(q['code'] == 'NAME_OBJECT' for q in questions)
    ap = tmp_path / 'approval.json'
    ap.write_bytes(M.encoded(approval))
    destination = tmp_path / 'must_not_exist'
    assert (
        M.main(
            [
                'build',
                '--base',
                str(BASE),
                '--source',
                str(source),
                '--approval',
                str(ap),
                '--output',
                str(destination),
            ]
        )
        == 2
    )
    assert not destination.exists()


def records():
    from nte_gear_optimizer_app.comparison_storage import seal

    f = ROOT / 'tests/fixtures/inventory_2c2/inventory_examples'
    rows = []
    oldstamp = {
        'package_id': APPROVAL['basis']['package_id'],
        'package_sha256': APPROVAL['basis']['payload_sha256'],
    }
    for i, identifier in enumerate(
        ('ARK_RAVENOUS_BLADE', *APPROVAL['neue_kennungen']['arks']), 10
    ):
        row = json.loads((f / '03_ark.json').read_bytes())['records'][0]
        row['id'] = f'00000000-0000-4000-8000-{i:012d}'
        row['ark_id']['value'] = identifier
        row['data_stamp'] = deepcopy(oldstamp)
        rows.append(seal(row))
    row = json.loads((f / '02_cartridge.json').read_bytes())['records'][0]
    row['set_id']['value'] = 'SET_CRIMSON_TWIN_BUTTERFLIES'
    row['data_stamp'] = deepcopy(oldstamp)
    rows.append(seal(row))
    return rows, oldstamp


@pytest.mark.parametrize('language', ['de', 'en'])
def test_native_inventory_comparison_plan_roundtrip(tmp_path, language):
    from nte_gear_optimizer_app import game_names as N, comparison_storage as S
    from nte_gear_optimizer_app import console_plans as C, console_transfer as T
    from nte_gear_optimizer_app.inventory_store import InventoryStore
    from nte_gear_optimizer_app.inventory_codec import export_chunks
    from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
    from nte_gear_optimizer_app.viewmodel import ComparisonViewModel
    from test_console_plans import item

    oldlanguage = N.selected_language()
    try:
        N.select_language(language)
        catalog = load_extended_catalog()
        rows, stamp = records()
        raw = export_chunks(rows, stamp, 'SYNTHETIC_2D5B')[0]
        inv = InventoryStore(tmp_path / 'inventory', catalog, 'SYNTHETIC_2D5B')
        preview = inv.plan_import(raw)
        assert not preview['rejected'] and not preview['deferred'], preview
        inv.apply_import(preview, {})
        before = inv.path.read_bytes()
        again = inv.plan_import(raw)
        assert not again['additions'] and not again['conflicts']
        inv.apply_import(again, {})
        assert inv.path.read_bytes() == before
        reopened = InventoryStore(
            tmp_path / 'inventory', catalog, 'SYNTHETIC_2D5B'
        ).load()
        assert [
            r['ark_id']['value'] for r in reopened.records if r['record_type'] == 'ARK'
        ] == [r['ark_id']['value'] for r in rows if r['record_type'] == 'ARK']
        assert not any('anderer Datenstand' in n for n in reopened.notices)
        exports = []
        for lang in ('de', 'en'):
            N.select_language(lang)
            exports.append(reopened.export())
        assert exports[0] == exports[1]
        vm = ComparisonViewModel(catalog)
        vm.choose_character('AKANE')
        vm.ark_id = 'ARK_RAVENOUS_BLADE'
        store = S.ComparisonStore(tmp_path / 'comparisons', catalog, 'SYNTHETIC_2D5B')
        original = store.save_named(vm, 'Synthetic comparison')
        payload = store.export()
        store.import_file(payload)
        loaded = S.ComparisonStore(
            tmp_path / 'comparisons', catalog, 'SYNTHETIC_2D5B'
        ).load()
        assert loaded.records[0] == original
        assert loaded.records[1]['name'] == 'Synthetic comparison (2)'
        assert loaded.records[1]['state'] == original['state']
        plan = C.new_plan('AKANE', 'Synthetic plan')
        plan['mask_id'] = 'CONSOLE_MASK_TYPE_1'
        assert C.set_piece(plan, item(), 1, 1) is None
        plans = C.ConsolePlanStore(tmp_path / 'plans')
        T.import_plans(plans, T.encode([plan]))
        first = plans.path.read_bytes()
        assert not T.import_plans(plans, T.encode([plan]))['changed']
        assert plans.path.read_bytes() == first
        assert C.ConsolePlanStore(tmp_path / 'plans').load().plans == [plan]
    finally:
        N.select_language(oldlanguage)


def test_stored_2d5_inventory_is_current_and_not_rewritten(tmp_path):
    from nte_gear_optimizer_app import comparison_storage as S
    from nte_gear_optimizer_app import console_plans as C, console_transfer as T
    from nte_gear_optimizer_app.inventory_store import InventoryStore
    from nte_gear_optimizer_app.inventory_codec import export_chunks
    from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
    from nte_gear_optimizer_app.viewmodel import ComparisonViewModel

    catalog = load_extended_catalog()
    old = deepcopy(catalog)
    old.update(json.loads((BASE / 'catalog.json').read_bytes()))
    # Frozen extended legacy records are unchanged; retain them in old catalogue.
    ids = {r['ArkID'] for r in old['Arks']}
    old['Arks'] += [
        deepcopy(r) for r in catalog['LegacyReference']['Arks'] if r['ArkID'] not in ids
    ]
    rows, stamp = records()
    rows = [
        r
        for r in rows
        if r.get('ark_id', {}).get('value') not in APPROVAL['neue_kennungen']['arks']
    ]
    store = InventoryStore(tmp_path, old, 'SYNTHETIC_2D5')
    plan = store.plan_import(export_chunks(rows, stamp, 'SYNTHETIC_2D5')[0])
    assert not plan['rejected']
    store.apply_import(plan, {})
    raw = {
        str(p.relative_to(tmp_path)): p.read_bytes()
        for p in tmp_path.rglob('*')
        if p.is_file()
    }
    loaded = InventoryStore(tmp_path, catalog, 'SYNTHETIC_2D5B').load()
    assert loaded.different_stamp_count() == 0
    # User decision: derived validation-cache pointer may change; payload pages must not.
    for name, payload in raw.items():
        if 'part_' in name:
            assert (tmp_path / name).read_bytes() == payload
    assert loaded.records == store.records
    assert loaded.different_stamp_count() == 0
    vm = ComparisonViewModel(old)
    vm.choose_character('AKANE')
    vm.ark_id = 'ARK_RAVENOUS_BLADE'
    comps = S.ComparisonStore(tmp_path / 'c', old, 'SYNTHETIC_2D5')
    comps.save_named(vm, 'Synthetic old')
    raw = comps.path.read_bytes()
    loadedc = S.ComparisonStore(tmp_path / 'c', catalog, 'SYNTHETIC_2D5B').load()
    assert loadedc.path.read_bytes() == raw
    assert not any('anderer Datenstand' in n for n in loadedc.notices)
    plans = C.ConsolePlanStore(tmp_path / 'p')
    T.import_plans(plans, T.encode([C.new_plan('AKANE', 'Synthetic old plan')]))
    raw = plans.path.read_bytes()
    assert C.ConsolePlanStore(tmp_path / 'p').load().path.read_bytes() == raw


@pytest.mark.parametrize(
    'identifier,character',
    [('ARK_FAR_SIDE_OF_THE_MOON', 'AKANE'), ('ARK_CRIME_AND_PUNISHMENT', 'BLACKBIRD')],
)
def test_new_arks_filtered_saved_reopened_without_level_interpolation(
    tmp_path, identifier, character
):
    from nte_gear_optimizer_app.legacy_reference import (
        load_extended_catalog,
        filter_arks,
    )
    from nte_gear_optimizer_app import comparison_storage as S
    from nte_gear_optimizer_app.viewmodel import ComparisonViewModel

    catalog = load_extended_catalog()
    mappings = json.loads((ASSETS / 'character_ark_types.json').read_bytes())
    choices, status = filter_arks(catalog['Arks'], character, mappings['Rows'])
    assert identifier in {r['ArkID'] for r in choices}
    vm = ComparisonViewModel(catalog)
    vm.choose_character(character)
    vm.ark_id = identifier
    store = S.ComparisonStore(tmp_path, catalog, 'SYNTHETIC_2D5B')
    rec = store.save_named(vm, 'Synthetic new ark')
    assert (
        S.ComparisonStore(tmp_path, catalog, 'SYNTHETIC_2D5B')
        .load()
        .records[0]['state']
        == rec['state']
    )
    observations = list(
        csv.DictReader(
            (SOURCE / 'ark_level_observations.tsv')
            .read_text(encoding='utf-8')
            .splitlines(),
            delimiter='\t',
        )
    )
    assert any(r['ArkID'] == identifier for r in observations)
    row = next(r for r in catalog['Arks'] if r['ArkID'] == identifier)
    assert row['Level'] == '80'
    vm.ark_level = '79'
    assert 'unbekannt' in vm.ark_summary()
    vm.ark_level = '80'
    assert row['BaseATK'] in vm.ark_summary()
