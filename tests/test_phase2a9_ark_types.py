from nte_gear_optimizer_app.ark_types import (
    canonical_type,
    character_type,
    load_character_ark_types,
    selection_warning,
)
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog, filter_arks
import pytest


def test_source_pairs_and_names_are_not_fabricated_ids():
    rows = load_character_ark_types()
    assert len(rows) == 53
    nitsa = [r for r in rows if r['CharacterName'] == 'Nitsa']
    assert (
        len(nitsa) == 1
        and nitsa[0]['SourceKind'] == 'SINGLE_GUIDE_OBSERVED'
        and nitsa[0]['SourceEvidence'].endswith('/nitsa')
    )
    rows = [r for r in rows if r['CharacterName'] != 'Nitsa']
    assert len(rows) == 52
    for name in {r['CharacterName'] for r in rows}:
        pair = [r for r in rows if r['CharacterName'] == name]
        assert len(pair) == 2 and len({r['SourceEvidence'] for r in pair}) == 2
        assert len({r['ArkType'] for r in pair}) == 1
    for row in rows:
        if row['CharacterName'] in ('Elyms', 'Exe'):
            assert (
                row['CharacterID'] == ''
                and row['IdentityMapping'] == 'NAME_ONLY_NO_PROJECT_ID'
            )


@pytest.mark.parametrize('kind', ['Gas', 'Liquid', 'Solid', 'Plasma', 'Condensate'])
def test_one_character_per_type_and_override(kind):
    rows = load_character_ark_types()
    char = next(r for r in rows if r['ArkType'] == kind and r['CharacterID'])
    arks = load_extended_catalog()['Arks']
    filtered, status = filter_arks(arks, char['CharacterID'], rows)
    assert filtered and status == 'SOURCED_TYPE_FILTER'
    assert all(canonical_type(r['ArkType']) == kind for r in filtered)
    assert filter_arks(arks, char['CharacterID'], rows, show_all=True)[0] == arks


def test_adler_eleven_and_unknown_fallback_and_mismatch_preserved():
    rows = load_character_ark_types()
    arks = load_extended_catalog()['Arks']
    assert character_type('ADLER', rows) == 'Condensate'
    assert len(filter_arks(arks, 'ADLER', rows)[0]) == 11
    assert filter_arks(arks, None, rows)[0] == arks
    assert filter_arks(arks, 'NOT_IN_MAPPING', rows)[0] == arks
    other = next(r for r in arks if canonical_type(r['ArkType']) != 'Condensate')
    assert selection_warning(arks, other['ArkID'], 'Condensate')
    assert other in arks
    assert not selection_warning(arks, None, 'Condensate')


def test_2d5_conflict_is_local_to_one_character(tmp_path, monkeypatch):
    import json
    from copy import deepcopy
    import nte_gear_optimizer_app.ark_types as module

    source = module._type_data()
    conflicting = deepcopy(source['Rows'][0])
    bad_id = conflicting['CharacterID']
    good = next(
        r for r in source['Rows'] if r['CharacterID'] and r['CharacterID'] != bad_id
    )
    conflicting['ArkType'] = 'Solid' if conflicting['ArkType'] != 'Solid' else 'Gas'
    data = {**source, 'Rows': source['Rows'] + [conflicting]}
    target = tmp_path / 'assets'
    target.mkdir()
    (target / 'character_ark_types.json').write_text(json.dumps(data), encoding='utf-8')
    monkeypatch.setattr(module, 'files', lambda _: tmp_path)
    loaded = module.load_character_ark_types()
    assert module.character_type(bad_id, loaded) is None
    assert module.character_type(good['CharacterID'], loaded) == module.canonical_type(
        good['ArkType']
    )
    assert loaded
