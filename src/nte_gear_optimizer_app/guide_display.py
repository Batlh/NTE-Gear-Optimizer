"""Display-only guide facts and source labels supplied by the data compiler."""

from datetime import datetime
from .inventory_fields import display_choice


def qualifier(row, catalog=None):
    if catalog is None:
        from .catalog import load_catalog

        catalog = load_catalog()
    raw = row.get('SourceQualifier') or ''
    return catalog.get('DataPresentation', {}).get('Qualifiers', {}).get(raw, raw)


def profile_name(row):
    return row.get('Name') or 'Standard'


def branch_notice(character_id, catalog):
    profiles = {
        r['BuildProfileID']
        for r in catalog['Profiles']
        if r['CharacterID'] == character_id
    }
    if not any(r['BuildProfileID'] in profiles for r in catalog['Branches']):
        return ''
    patch = catalog.get('BranchesSourcePatch') or 'unbekannt'
    return f'Angaben zu den Leistungszweigen stammen aus Patch {patch} und sind für den aktuellen Patch nicht nachgeprüft.'


def guide_lines(rows, catalog):
    if not rows:
        return []
    lines = ['Richtwerte aus Guides; die vollständige Bonusbasis ist nicht belegt.']
    profiles = {r['BuildProfileID']: r for r in catalog['Profiles']}
    sources = catalog.get('DataPresentation', {}).get('Sources', {})
    previous = None
    for row in rows:
        if row.get('BuildProfileID') != previous:
            previous = row.get('BuildProfileID')
            lines.append(profile_name(profiles.get(previous, {})))
        label = display_choice('stat_id', row['StatID'], catalog)
        if label.startswith('STAT_'):
            label = 'Weiterer Richtwert'
        value = (
            str(row['Minimum']).replace('.', ',')
            if row.get('Minimum') is not None
            else 'unbekannt'
        )
        if row.get('RangeUpper') is not None:
            value += ' bis ' + str(row['RangeUpper']).replace('.', ',')
        if row.get('Unit') == 'PERCENT_POINTS':
            value += ' %'
        note = qualifier(row, catalog)
        source = sources.get(row.get('SourceID'), {}).get('Name') or 'Guide-Quelle'
        date = row.get('RetrievedAtUTC')
        if date:
            date = datetime.fromisoformat(date.replace('Z', '+00:00')).strftime(
                '%d.%m.%Y'
            )
        lines.append(
            label
            + ': '
            + value
            + (' · ' + note if note else '')
            + ' · '
            + source
            + ', '
            + (date or 'Lesedatum unbekannt')
        )
    characters = {
        r.get('CharacterID')
        or profiles.get(r.get('BuildProfileID'), {}).get('CharacterID')
        for r in rows
    }
    for character in sorted(c for c in characters if c):
        notice = branch_notice(character, catalog)
        if notice:
            lines.append(notice)
    return lines
