"""Display-only guide facts; no scoring or inferred missing values."""

from datetime import datetime
from .inventory_fields import display_choice


def qualifier(row):
    value = (row.get('SourceQualifier') or '').strip()
    lookup = {
        'before 56% from Cartridge set bonus.': 'vor 56 % aus dem Kassetten-Set',
        'before 80% from Arc buff.': 'vor 80 % aus dem Ark-Effekt',
        '(Before Arc bonus)': 'vor Ark-Bonus',
        '(before set bonus)': 'vor Set-Bonus',
        'after set and Arc': 'nach Set und Ark',
        '(out of combat)': 'außerhalb des Kampfes',
        'before Passive 1 or Street Boxer set bonus': 'vor Passiv 1 oder Street-Boxer-Set',
        'before A2 or Street Boxer set bonus': 'vor A2 oder Street-Boxer-Set',
        'plus': 'enthält Ark- und bedingte Boni',
        'listed_without_plus': 'enthält Ark- und bedingte Boni',
    }
    if value in lookup:
        return lookup[value]
    if value.startswith('before Hathor'):
        return 'vor Hathors Remora-Passiv oder 14 % extra aus Street Boxer'
    if row.get('CharacterID') == 'ZANKOU':
        return 'gilt laut Quelle für beide Zankou-Profile'
    if row.get('BuildProfileID') == 'BUILD_DAFFODILL_A2_A3_A5':
        return ''
    return value


def profile_name(row):
    if row['BuildProfileID'] == 'BUILD_DAFFODILL_A2_A3_A5':
        return 'Erwachen 2+, A3 und A5'
    value = row.get('Name') or 'Standard'
    return 'Standard' if value in ('Default', 'Guide 1.5') else value


def guide_lines(rows, catalog):
    if not rows:
        return []
    lines = ['Richtwerte aus Guides; die vollständige Bonusbasis ist nicht belegt.']
    names = {r['BuildProfileID']: profile_name(r) for r in catalog['Profiles']}
    previous = None
    for row in rows:
        if row.get('BuildProfileID') != previous:
            previous = row.get('BuildProfileID')
            lines.append(names.get(previous, 'Profil ohne Namen'))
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
        note = qualifier(row)
        source = (
            'Prydwen'
            if str(row.get('SourceID', '')).startswith(('PW_', 'P16_PW', 'P16R_PW'))
            else 'Guide-Quelle'
        )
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
    lines.append('Leistungszweige: Stand 1.4, für den aktuellen Patch ungeprüft.')
    return lines
