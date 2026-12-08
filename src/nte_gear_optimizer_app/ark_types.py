"""Approved optional display filter; never an engine compatibility gate."""

import json
from functools import cache
from importlib.resources import files


@cache
def type_aliases():
    data = json.loads(
        files('nte_gear_optimizer_app')
        .joinpath('assets/character_ark_types.json')
        .read_text(encoding='utf-8')
    )
    return {r['From']: r['To'] for r in data['Aliases']}


def canonical_type(value):
    return type_aliases().get(value, value)


def load_character_ark_types():
    try:
        data = json.loads(
            files('nte_gear_optimizer_app')
            .joinpath('assets/character_ark_types.json')
            .read_text(encoding='utf-8')
        )
    except OSError, ValueError:
        return []
    rows = data['Rows']
    assert len(rows) == 52
    assert len({r['CharacterName'] for r in rows}) == 26
    assert all(
        r['Status'] == 'GUIDE_X2_USER_SPOTCHECK'
        and r['SourceEvidence']
        and r['AbrufUTC']
        and r['Patch']
        for r in rows
    )
    return rows


def character_type(character_id, mappings, character_name=None):
    matches = [
        r
        for r in mappings
        if (
            (character_id is not None and r.get('CharacterID') == character_id)
            or (
                not r.get('CharacterID')
                and character_name is not None
                and r.get('CharacterName', '').casefold() == character_name.casefold()
            )
        )
    ]
    known = {
        canonical_type(r.get('ArkType'))
        for r in matches
        if r.get('SourceKind') in ('USER_INGAME', 'GUIDE_X2_USER_SPOTCHECK')
        and r.get('SourceEvidence', '').strip()
        and canonical_type(r.get('ArkType'))
        in ('Gas', 'Liquid', 'Solid', 'Plasma', 'Condensate')
    }
    return next(iter(known)) if len(known) == 1 else None


def selection_warning(arks, ark_id, expected):
    row = next((r for r in arks if r['ArkID'] == ark_id), None)
    if row is not None and expected and canonical_type(row.get('ArkType')) != expected:
        return 'Gewählte Ark passt nicht zum Typ des Charakters. Die Auswahl bleibt erhalten.'
    return ''
