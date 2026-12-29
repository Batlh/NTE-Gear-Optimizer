"""Approved optional display filter; never an engine compatibility gate."""

import json
from functools import cache
from importlib.resources import files


def _type_data(data=None):
    try:
        if data is None:
            data = json.loads(
                files('nte_gear_optimizer_app')
                .joinpath('assets/character_ark_types.json')
                .read_text(encoding='utf-8')
            )
        if (
            not isinstance(data, dict)
            or not isinstance(data.get('Rows'), list)
            or not isinstance(data.get('Aliases'), list)
        ):
            return None
        aliases = {r['From']: r['To'] for r in data['Aliases']}
        allowed = {'Gas', 'Liquid', 'Solid', 'Plasma', 'Condensate'}
        seen = {}
        conflicts = set()
        valid_rows = []
        for row in data['Rows']:
            if (
                not isinstance(row, dict)
                or row.get('Status')
                not in ('GUIDE_X2_USER_SPOTCHECK', 'SINGLE_GUIDE_OBSERVED')
                or not all(
                    row.get(k)
                    for k in ('CharacterName', 'SourceEvidence', 'AbrufUTC', 'Patch')
                )
            ):
                continue
            value = aliases.get(row.get('ArkType'), row.get('ArkType'))
            identity = (
                ('ID', row['CharacterID'])
                if row.get('CharacterID')
                else ('NAME', row['CharacterName'].casefold())
            )
            if value not in allowed or identity in seen and seen[identity] != value:
                conflicts.add(identity)
            else:
                seen[identity] = value
                valid_rows.append((identity, row))
        return {
            **data,
            'Rows': [row for identity, row in valid_rows if identity not in conflicts],
        }
    except OSError, ValueError, TypeError, KeyError:
        return None


@cache
def type_aliases():
    data = _type_data()
    return {r['From']: r['To'] for r in data['Aliases']} if data is not None else {}


def canonical_type(value):
    return type_aliases().get(value, value)


def load_character_ark_types():
    data = _type_data()
    return data['Rows'] if data is not None else []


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
        if r.get('SourceKind')
        in ('USER_INGAME', 'GUIDE_X2_USER_SPOTCHECK', 'SINGLE_GUIDE_OBSERVED')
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
