"""Display-only table from catalog facts; never a calculation or target resolver."""

from .game_names import display_name
from collections import Counter
from datetime import datetime
from decimal import Decimal, InvalidOperation
from .guide_display import qualifier, profile_name, branch_notice
from .inventory_fields import display_choice

ORDER = [
    'STAT_ATK',
    'STAT_HP',
    'STAT_DEF',
    'STAT_CRIT_RATE',
    'STAT_CRIT_DMG',
    'STAT_CYCLE_INTENSITY',
    'STAT_BREAK_INTENSITY',
    'STAT_UNIVERSAL_DMG',
]
FOOTNOTE = 'Zur Orientierung. Welche Boni eingerechnet sind, steht nur dabei, wenn der Guide es nennt.'


def number(raw):
    if raw is None:
        return 'unbekannt'
    try:
        value = Decimal(str(raw))
        if not value.is_finite():
            return 'unbekannt'
        out = format(value, ',f')
        if '.' in out:
            out = out.rstrip('0').rstrip('.')
        return out.replace(',', '\0').replace('.', ',').replace('\0', '.')
    except InvalidOperation:
        return 'unbekannt'


def source(row, catalog):
    entry = (
        catalog.get('DataPresentation', {})
        .get('Sources', {})
        .get(row.get('SourceID'), {})
    )
    name = entry.get('Name') or 'unbekannter Quelle'
    date = row.get('RetrievedAtUTC')
    try:
        date = (
            datetime.fromisoformat(date.replace('Z', '+00:00')).strftime('%d.%m.%Y')
            if date
            else 'unbekannt'
        )
    except ValueError, TypeError:
        date = 'unbekannt'
    return 'Guide von ' + name + ', gelesen am ' + date


def table_model(catalog, character_id, profile_id=None):
    character = next(
        (r for r in catalog['Characters'] if r['CharacterID'] == character_id), None
    )
    result = {
        'title': 'Zielwerte für '
        + display_name(
            'CHARACTER', character_id, character['CharacterName'], catalog=catalog
        )
        if character
        else 'Zielwerte',
        'source': '',
        'columns': [],
        'rows': [],
        'notes': [],
        'footnote': FOOTNOTE,
        'empty': 'Bitte zuerst einen Charakter wählen.' if character is None else '',
        'branch_notice': branch_notice(character_id, catalog) if character else '',
    }
    if character is None:
        return result
    profiles = [
        p
        for p in catalog['Profiles']
        if p['CharacterID'] == character_id
        and (profile_id is None or p['BuildProfileID'] == profile_id)
    ]
    rows = [
        r
        for r in catalog['GuideTargets']
        if any(p['BuildProfileID'] == r['BuildProfileID'] for p in profiles)
    ]
    if not rows:
        result['empty'] = 'Für diese Auswahl gibt es keine Zielwerte im Guide.'
        return result
    # Keep profiles with no facts visible as dashes when other profiles have facts.
    result['columns'] = [
        {
            'id': p['BuildProfileID'],
            'label': 'Ziel' if len(profiles) == 1 else profile_name(p),
            'profile_name': profile_name(p),
        }
        for p in profiles
    ]
    common = Counter(source(r, catalog) for r in rows).most_common(1)[0][0]
    result['source'] = common
    shared = {}
    for p in profiles:
        own = [r for r in rows if r['BuildProfileID'] == p['BuildProfileID']]
        notes = {qualifier(r, catalog) for r in own}
        if len(notes) == 1 and next(iter(notes)):
            shared[p['BuildProfileID']] = next(iter(notes))
    if shared:
        if len(shared) == len(profiles) and len(set(shared.values())) == 1:
            result['notes'] = [next(iter(shared.values()))]
        else:
            result['notes'] = [
                (profile_name(p) + ': ' if len(profiles) > 1 else '')
                + shared[p['BuildProfileID']]
                for p in profiles
                if p['BuildProfileID'] in shared
            ]
    stats = sorted(
        {r['StatID'] for r in rows},
        key=lambda st: (
            ORDER.index(st) if st in ORDER else len(ORDER),
            display_choice('stat_id', st, catalog),
        ),
    )
    for stat in stats:
        cells = []
        for p in profiles:
            found = next(
                (
                    r
                    for r in rows
                    if r['BuildProfileID'] == p['BuildProfileID']
                    and r['StatID'] == stat
                ),
                None,
            )
            cell = {
                'profile_id': p['BuildProfileID'],
                'stat_id': stat,
                'value': '–',
                'note': '',
                'source_note': '',
            }
            if found is not None:
                cell['value'] = number(found.get('Minimum'))
                if found.get('RangeUpper') is not None:
                    cell['value'] += ' bis ' + number(found['RangeUpper'])
                if found.get('Unit') == 'PERCENT_POINTS':
                    cell['value'] += ' %'
                cell['note'] = (
                    '' if p['BuildProfileID'] in shared else qualifier(found, catalog)
                )
                cell['source_note'] = (
                    '' if source(found, catalog) == common else source(found, catalog)
                )
                cell['source_qualifier'] = found.get('SourceQualifier')
            cells.append(cell)
        label = display_choice('stat_id', stat, catalog)
        if stat == 'STAT_UNIVERSAL_DMG':
            label = 'Allg. Schaden'
        result['rows'].append({'stat_id': stat, 'label': label, 'cells': cells})
    return result
