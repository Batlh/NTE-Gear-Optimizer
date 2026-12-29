"""Inventory form descriptors; every editable fact has an unknown option."""

from .inventory_codec import evidence
from .stat_aliases import canonical_stat, unique_stat_choices


def fields(record, catalog):
    e = evidence()

    def field(path, label, kind='choice', choices=()):
        choices = list(choices)
        if path.endswith('.stat_id'):
            node = record
            for part in path.split('.'):
                node = node[int(part)] if isinstance(node, list) else node[part]
            current = node.get('value')
            if current is not None:
                choices = [
                    current
                    if canonical_stat(value) == canonical_stat(current)
                    else value
                    for value in choices
                ]
        return {'path': path, 'label': label, 'kind': kind, 'choices': choices}

    stats = unique_stat_choices(
        set(e['stat_units'])
        | {r['CanonicalID'] for r in e['registry'] if r['IDType'] == 'STAT'}
    )
    result = []
    kind = record['record_type']
    if kind != 'ASSIGNMENT':
        result.append(field('rarity', 'Seltenheit', choices=['B', 'A', 'S']))
    if kind == 'MODULE':
        result += [
            field('module_type', 'Modultyp', choices=['II', 'III', 'IV']),
            field(
                'native_shape_id',
                'Form',
                choices=[
                    r['CanonicalID']
                    for r in e['registry']
                    if r['IDType'] == 'MODULE_SHAPE'
                ],
            ),
        ]
    if kind == 'CARTRIDGE':
        result.append(
            field(
                'set_id',
                'Set',
                choices=sorted(
                    {r['SetID'] for r in e['legacy_sets'] + e['current_sets']}
                ),
            )
        )
    if kind in ('MODULE', 'CARTRIDGE'):
        result.append(field('enhancement_level', 'Verstärkungsstufe', 'integer'))
    if kind == 'ARK':
        result += [
            field(
                'ark_id', 'Ark', choices=sorted({r['ArkID'] for r in catalog['Arks']})
            ),
            field('level', 'Stufe', 'integer'),
            field('ascension_stage', 'Sterne', 'integer'),
            field('mixing', 'Mixing', 'integer'),
        ]
    if kind == 'MODULE':
        result += [
            field('main_stats.STAT_ATK.value', 'Hauptwert ANG', 'decimal'),
            field('main_stats.STAT_HP.value', 'Hauptwert LP', 'decimal'),
        ]
    else:
        for prefix, label in [
            ('main_stat', 'Hauptwert'),
            ('secondary_stat', 'Sekundärwert'),
        ]:
            if prefix not in record:
                continue
            allowed = (
                e['cartridge_main_ids']
                if kind == 'CARTRIDGE' and prefix == 'main_stat'
                else stats
            )
            result += [
                field(
                    prefix + '.stat_id',
                    label + ' – Stat',
                    choices=unique_stat_choices(allowed),
                ),
                field(prefix + '.value', label + ' – Wert', 'decimal'),
            ]
    for sub in record.get('substats', []):
        prefix = 'substats.' + str(sub['slot'] - 1)
        label = 'Nebenwert ' + str(sub['slot'])
        result += [
            field(prefix + '.stat_id', label + ' – Stat', choices=stats),
            field(prefix + '.value', label + ' – Wert', 'decimal'),
        ]
    return result


def display_choice(path, value, catalog):
    from .game_names import name_pair

    if path == 'ark_id':
        row = next((r for r in catalog['Arks'] if r['ArkID'] == value), {})
        from .legacy_reference import ark_display_name

        return ark_display_name(row) if row else value
    if path == 'set_id':
        row = next(
            (
                r
                for r in evidence()['legacy_sets'] + evidence()['current_sets']
                if r['SetID'] == value
            ),
            {},
        )
        pair = name_pair(
            'SET', value, row.get('SetName') or 'Unbekanntes Set', catalog=catalog
        )
        return (
            pair['primary']
            + ('\n' + pair['secondary'] if pair['secondary'] else '')
            + ' · für den aktuellen Stand ungeprüft'
            if row
            else 'Unbekanntes Set · für den aktuellen Stand ungeprüft'
        )
    labels = {
        'STAT_ATK_FLAT': 'ANG',
        'STAT_HP_FLAT': 'LP',
        'STAT_DEF_FLAT': 'VER',
        'STAT_BASIC_ATTACK_DMG': 'Standardangriffs-Schaden',
        'STAT_CHARGE_EFFICIENCY': 'Aufladeeffizienz',
        'STAT_DAMAGE_DEALT_REDUCTION': 'Verringerung des Schadensbonus',
        'STAT_ENEMY_CHAOS_RES_IGNORE': 'Chaos-Widerstand ignorieren',
        'STAT_ENEMY_DEF_IGNORE': 'Gegnerische Verteidigung ignorieren',
        'STAT_OTHER_DMG': 'Weiterer Schadensbonus',
        'STAT_SHIELD_STRENGTH': 'Schildstärke',
        'STAT_SKILL_DMG': 'Fähigkeits-Schaden',
        'STAT_ULTIMATE_DMG': 'Ultimativer Schaden',
        'STAT_ATK': 'ANG',
        'STAT_HP': 'LP',
        'STAT_DEF': 'VER',
        'STAT_ATK_PCT': 'ANG %',
        'STAT_HP_PCT': 'LP %',
        'STAT_DEF_PCT': 'VER %',
        'STAT_CRIT_RATE': 'Krit-Rate',
        'STAT_CRIT_DMG': 'Krit-Schaden',
        'STAT_UNIVERSAL_DMG': 'Allgemeiner Schaden',
        'STAT_HEALING': 'Heilungsbonus',
        'STAT_BREAK': 'Bruchstärke',
        'STAT_BREAK_INTENSITY': 'Bruchstärke',
        'STAT_CYCLE': 'Zyklusstärke',
        'STAT_CYCLE_INTENSITY': 'Zyklusstärke',
        'STAT_ANIMA_DMG': 'Anima-Schaden',
        'STAT_CHAOS_DMG': 'Chaos-Schaden',
        'STAT_COSMOS_DMG': 'Cosmos-Schaden',
        'STAT_INCANTATION_DMG': 'Incantation-Schaden',
        'STAT_LAKSHANA_DMG': 'Lakshana-Schaden',
        'STAT_MENTAL_DMG': 'Mental-Schaden',
        'STAT_PSYCHE_DMG': 'Psyche-Schaden',
    }
    return labels.get(value, value)
