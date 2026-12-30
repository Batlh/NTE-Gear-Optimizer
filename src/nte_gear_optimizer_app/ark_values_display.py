"""Selection-page text only: never supplies or changes a calculation input."""

from decimal import Decimal, InvalidOperation

from .viewmodel import ark_level_hint
from .inventory_fields import display_choice


def _number(value):
    if value is None or value == '':
        return None
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        return None
    if not number.is_finite():
        return None
    return format(number, 'f').replace('.', ',')


def ark_values(catalog, ark_id, level):
    row = next((r for r in catalog['Arks'] if r['ArkID'] == ark_id), None)
    if row is None:
        return ''
    if row.get('DataStatus') == 'V028_UNVERIFIED_FOR_15':
        return (
            'Grundwerte für Patch '
            + catalog['Patch']
            + ' ungeprüft. Ältere Werte stehen unter „Alte Daten ansehen“.'
        )
    if ark_level_hint(level):
        # The existing field hint remains responsible for invalid input.
        return ''
    if not level or not level.strip():
        return 'Stufe nicht angegeben.'
    if int(level.strip()) < 80:
        return 'Werte unter Stufe 80 sind unbekannt.'
    if str(row.get('Level')) != '80':
        return 'Grundwerte für diese Stufe sind unbekannt.'
    known = []
    atk = _number(row.get('BaseATK'))
    if atk is not None:
        known.append('Grund-ANG ' + atk)
    secondary = _number(row.get('SecondaryValue'))
    stat = row.get('SecondaryStatID')
    if secondary is not None and stat and row.get('Unit') in ('FLAT', 'PERCENT_POINTS'):
        known.append(
            display_choice('stat_id', stat, catalog)
            + ' '
            + secondary
            + (' %' if row['Unit'] == 'PERCENT_POINTS' else '')
        )
    return (
        'Stufe 80: ' + ' · '.join(known)
        if known
        else 'Grundwerte für diese Stufe sind unbekannt.'
    )
