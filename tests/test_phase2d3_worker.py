"""Synthetic inputs through the same App/Worker domain code; no new game facts."""

import json
from pathlib import Path
import pytest
from nte_gear_optimizer_app import console_plans as C, comparison_storage as S
from nte_gear_optimizer_app.ark_types import character_type, load_character_ark_types
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
from nte_gear_optimizer_app.viewmodel import ComparisonViewModel
from nte_gear_optimizer_app.guide_display import guide_lines


def configured(character, profile):
    vm = ComparisonViewModel(load_extended_catalog())
    vm.choose_character(character)
    vm.choose_profile(profile)
    for key, value in {
        'ProfileType': 'DAMAGE',
        'ScalingStat': 'ANG',
        'CritEligible': 'FALSE',
        'BreakEligible': 'FALSE',
        'CycleType': 'NONE',
    }.items():
        vm.set_override(key, value)
    for group in vm.groups():
        vm.zero_group(group)
    for group in vm.groups(parts=True):
        vm.zero_group(group, parts=True)
    vm.current['ScaleDirect'] = '1000'
    vm.item_y['ScaleDirect'] = '10'
    return vm


def test_nitsa_manual_comparison_geometry_and_solid_filter_are_independent():
    vm = configured('NITSA', 'BUILD_NITSA_DEFAULT')
    assert vm.calculate()['engine']['Verdict'] == 'BETTER'
    assert C.character_geometry('NITSA') == C.character_geometry('CHAR_NITSA')
    assert C.character_geometry('NITSA')['mask_id'] == 'CONSOLE_MASK_TYPE_3'
    assert character_type('NITSA', load_character_ark_types()) == 'Solid'


def test_e8_literal_name_comparison_export_import_and_unknown_lower_levels():
    vm = configured('ADLER', 'BUILD_ADLER_DEFAULT')
    vm.choose_ark('ARK_E8_Q')
    assert (
        next(r for r in vm.catalog['Arks'] if r['ArkID'] == 'ARK_E8_Q')['ArkName']
        == 'e8=Q#'
    )
    vm.ark_level = '80'
    assert 'e8=Q#' in vm.ark_summary() and '570' in vm.ark_summary()
    vm.ark_level = '79'
    assert 'unbekannt' in vm.ark_summary()
    record = S.make_record(vm, 'Synthetic e8=Q#', S.data_stamp(vm.catalog))
    payload = S.canonical(S.envelope([record], S.data_stamp(vm.catalog), 'same'))
    result = S.import_records(payload, vm.catalog)
    assert (
        not result['rejected'] and result['records'][0]['state']['ark_id'] == 'ARK_E8_Q'
    )
    assert result['records'][0]['name'] == 'Synthetic e8=Q#'


@pytest.mark.parametrize(
    'character', ['AKANE', 'ZERO', 'LINKO', 'NITSA', 'EXE', 'DAFFODILL', 'ZANKOU']
)
def test_guide_profiles_separate_no_duplicate_stats(character):
    catalog = load_extended_catalog()
    rows = [r for r in catalog['GuideTargets'] if r['CharacterID'] == character]
    keys = [(r['BuildProfileID'], r['StatID']) for r in rows]
    assert len(keys) == len(set(keys))
    text = '\n'.join(guide_lines(rows, catalog))
    assert all(code not in text for code in ['STAT_', 'BUILD_', 'INV-', 'ERR_'])
    if len({r['BuildProfileID'] for r in rows}) > 1:
        profiles = [
            r
            for r in catalog['Profiles']
            if r['BuildProfileID'] in {v['BuildProfileID'] for v in rows}
        ]
        from nte_gear_optimizer_app.guide_display import profile_name

        assert all(profile_name(p) in text for p in profiles)


def test_e8_inventory_unknown_fields_roundtrip_keeps_literal_master_id():
    from nte_gear_optimizer_app.inventory_draft import new_record, RecordDraft
    from nte_gear_optimizer_app.inventory_codec import validate_file, export_chunks

    catalog = load_extended_catalog()
    draft = RecordDraft(new_record('ARK', catalog), catalog)
    assert draft.set_value('ark_id', 'ARK_E8_Q')
    record, _ = draft.validated()
    payload = export_chunks([record], record['data_stamp'], 'same')[0]
    result = validate_file(payload, catalog=catalog)
    assert (
        not result['rejected'] and result['records'][0]['ark_id']['value'] == 'ARK_E8_Q'
    )
    assert result['records'][0]['checksum'] == record['checksum']


@pytest.mark.parametrize('character', ['ZERO', 'ZANKOU', 'DAFFODILL'])
def test_unselected_profile_actual_viewmodel_displays_all_guide_groups(character):
    vm = ComparisonViewModel(load_extended_catalog())
    vm.choose_character(character)
    assert vm.profile_id is None
    result = vm.calculate()
    profiles = {r['BuildProfileID'] for r in result['guide']}
    assert len(profiles) > 1
    from nte_gear_optimizer_app.guide_display import profile_name

    text = vm.compact_display()
    assert all(
        profile_name(p) in text
        for p in vm.catalog['Profiles']
        if p['BuildProfileID'] in profiles
    )
