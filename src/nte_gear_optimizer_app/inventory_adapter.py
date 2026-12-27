"""Translate only existing piece-stat relationships to comparison inputs.

No Ark-base-to-flat-ATK conversion, total-character calculation, set effects,
gameplay aliases, new fingerprint components, or implicit zero-fill.
"""

from copy import deepcopy
from decimal import Decimal, localcontext

from .inventory_codec import fact_value
from .stat_aliases import canonical_stat


DIRECT = {
    'STAT_CRIT_RATE': ('CritRatePP', 'PERCENT_POINTS'),
    'STAT_CRIT_DMG': ('CritDamagePP', 'PERCENT_POINTS'),
    'STAT_UNIVERSAL_DMG': ('UniversalPP', 'PERCENT_POINTS'),
    'STAT_CYCLE_INTENSITY': ('CycleIntensity', 'FLAT'),
    'STAT_HEALING': ('HealingPP', 'PERCENT_POINTS'),
}
FLAT = {'ANG': 'STAT_ATK', 'LP': 'STAT_HP', 'VER': 'STAT_DEF'}
MAPPING_SOURCES = {
    'STAT_CRIT_RATE': 'src/nte_gear_optimizer_app/viewmodel.py: calculate, mapping STAT_CRIT_RATE -> CritRatePP',
    'STAT_CRIT_DMG': 'src/nte_gear_optimizer_app/viewmodel.py: calculate, mapping STAT_CRIT_DMG -> CritDamagePP',
    'STAT_UNIVERSAL_DMG': 'src/nte_gear_optimizer_app/viewmodel.py: calculate, mapping STAT_UNIVERSAL_DMG -> UniversalPP',
    'STAT_CYCLE_INTENSITY': 'src/nte_gear_optimizer_app/viewmodel.py: calculate, mapping STAT_CYCLE_INTENSITY -> CycleIntensity; approved stat_aliases.tsv interpreted centrally',
    'STAT_HEALING': 'src/nte_gear_optimizer/comparison/factors.py: factor_values, HEAL uses HealingPP/100; catalogue_evidence.stat_units STAT_HEALING',
    'STAT_ATK': 'src/nte_gear_optimizer_app/viewmodel.py: calculate, ScalingStat ANG -> STAT_ATK -> ScaleDirect (piece FLAT only)',
    'STAT_HP': 'src/nte_gear_optimizer_app/viewmodel.py: calculate, ScalingStat LP -> STAT_HP -> ScaleDirect (piece FLAT only)',
    'STAT_DEF': 'src/nte_gear_optimizer_app/viewmodel.py: calculate, ScalingStat VER -> STAT_DEF -> ScaleDirect (piece FLAT only)',
    'STAT_ATK_PCT': 'src/nte_gear_optimizer/panels/resolution.py: atomic_atk equipment_pp; comparison/swap.py: ScalingPercentPP and white_panel_base (ANG only)',
    'ELEMENT_MATCH': 'assets/catalog.json Branches.DamageElementStatID equality; comparison/factors.py factor_values ElementPP/100',
}


def field_for(stat_id, profile, kind):
    stat_id = canonical_stat(stat_id)
    if stat_id in DIRECT:
        return DIRECT[stat_id]
    if kind != 'ARK' and stat_id == FLAT.get(profile.get('ScalingStat')):
        return 'ScaleDirect', 'FLAT'
    if (
        kind != 'ARK'
        and stat_id == 'STAT_ATK_PCT'
        and profile.get('ScalingStat') == 'ANG'
    ):
        return 'ScalingPercentPP', 'PERCENT_POINTS'
    if stat_id is not None and stat_id == profile.get('DamageElementStatID'):
        return 'ElementPP', 'PERCENT_POINTS'
    return None


def components(record):
    kind = record['record_type']
    if kind == 'MODULE':
        for key, node in record['main_stats'].items():
            yield '$.main_stats.' + key, node, True
    elif kind in ('CARTRIDGE', 'ARK'):
        yield '$.main_stat', record['main_stat'], True
    if kind == 'ARK':
        yield '$.secondary_stat', record['secondary_stat'], True
    level = fact_value(record.get('enhancement_level'))
    for node in record.get('substats', []):
        active = None if level is None else level >= 5 * node['slot']
        yield '$.substats[' + str(node['slot']) + ']', node, active


def adapt_piece(record, profile, *, input_fields, slot):
    if slot not in ('x', 'y'):
        raise ValueError(
            'Gesamtwerte-Übernahme nicht freigegeben; aktuelles/neues Teil verwenden'
        )
    values = {field: None for field in input_fields}
    contributions = {}
    unknown = set()
    notes = []
    for path, node, active in components(record):
        stat = fact_value(node['stat_id'])
        if active is False:
            notes.append(
                path + ': noch nicht freigeschaltet; gespeicherter Wert bleibt erhalten'
            )
            continue
        mapping = field_for(stat, profile, record['record_type'])
        if stat is None:
            unknown.update(values)
            notes.append(
                path + ': Stat unbekannt – mögliche Beiträge bleiben unbekannt'
            )
            continue
        if mapping is None:
            if canonical_stat(stat) == 'STAT_BREAK_INTENSITY':
                notes.append(
                    'Bruchstärke hat hier kein Teil-Eingabefeld. Der Wert bleibt im Inventar und in der Konsolensumme erhalten.'
                )
            else:
                notes.append(
                    path + ' ' + stat + ': nicht in diesen Vergleich übernehmbar'
                )
            continue
        field, unit = mapping
        if field not in values:
            notes.append(path + ' ' + stat + ': nicht in diesen Vergleich übernehmbar')
            continue
        value = fact_value(node['value'])
        if active is None or value is None or fact_value(node['unit']) != unit:
            unknown.add(field)
            notes.append(path + ': Beitrag für ' + field + ' unbekannt')
            continue
        contributions.setdefault(field, []).append(Decimal(value))
    for field, numbers in contributions.items():
        if field not in unknown:
            # Aggregation of MAIN plus active SUB for the same existing input
            # field; this is transport preparation, not performance scoring.
            from nte_gear_optimizer.numbers import text
            from .comparison_storage import MAX_NUMBER_LENGTH

            with localcontext() as context:
                context.prec = max(
                    120,
                    sum(
                        len(n.as_tuple().digits) + abs(n.as_tuple().exponent)
                        for n in numbers
                    )
                    + len(numbers)
                    + 1,
                )
                result = text(sum(numbers, Decimal(0)))
            if len(result) <= MAX_NUMBER_LENGTH:
                values[field] = result
            else:
                notes.append(
                    field
                    + ': nicht in diesen Vergleich übernehmbar – Eingabegrenze des Vergleichs; Inventarwert bleibt vollständig erhalten'
                )
    if record['record_type'] == 'ARK':
        notes.append(
            'Ark-Grundwert, Effekte, Sterne und Mixing werden nicht als flache Teilwerte umgedeutet; keine vollständige Ark-Simulation.'
        )
    notes.append(
        'Fehlende Beiträge bleiben unbekannt. Keine stillen Nullen; bei Bedarf ausdrücklich „kein Bonus (0)“ wählen.'
    )
    reference = {
        'item_id': record['id'],
        'item_checksum': record['checksum'],
        'data_stamp': deepcopy(record['data_stamp']),
        'input_snapshot': deepcopy(values),
    }
    return {'inputs': values, 'reference': reference, 'notes': notes}


def reference_status(
    reference, records, archived, current_inputs, *, checksum_matches=None
):
    if reference['item_id'] in archived:
        return 'Stück entfernt'
    item = next((r for r in records if r['id'] == reference['item_id']), None)
    if item is None:
        return 'Stück entfernt'
    if item['checksum'] != reference['item_checksum'] and not (
        checksum_matches and checksum_matches(reference['item_checksum'], item)
    ):
        return 'Inventarstück geändert'
    if dict(current_inputs) != reference['input_snapshot']:
        return 'Eingaben seit Übernahme von Hand bearbeitet'
    return 'Inventar-Schnappschuss unverändert'
