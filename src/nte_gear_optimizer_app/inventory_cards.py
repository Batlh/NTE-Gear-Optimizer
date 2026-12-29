"""Shared, calculation-free inventory card data for native and browser lists."""

from .inventory_codec import fact_value, evidence
from .inventory_canonical import display_number
from .inventory_fields import display_choice
from .game_names import name_pair, display_name
from .console_plans import geometry


def equipped_index(records, catalog, archived=()):
    hidden = set(archived)
    names = {
        r['CharacterID']: display_name(
            'CHARACTER', r['CharacterID'], r['CharacterName'], catalog=catalog
        )
        for r in catalog.get('Characters', [])
    }
    result = {}
    for row in records:
        if (
            row.get('record_type') == 'ASSIGNMENT'
            and row.get('relationship') == 'EQUIPPED'
            and row['id'] not in hidden
        ):
            name = names.get(fact_value(row.get('character_id')))
            if name:
                result.setdefault(row['item_id'], []).append('bei ' + name)
    return {key: list(dict.fromkeys(value)) for key, value in result.items()}


def stat_text(row, catalog):
    ident, value, unit = (fact_value(row.get(k)) for k in ('stat_id', 'value', 'unit'))
    if ident is None or value is None or unit is None:
        return None
    label = display_choice('stat_id', ident, catalog)
    if label == ident:
        label = 'Wert'
    # Units belong after the number, never twice in label and number.
    label = label.removesuffix(' %').strip()
    return (
        label + ' ' + display_number(value) + (' %' if unit == 'PERCENT_POINTS' else '')
    )


def card(record, catalog, carriers=None):
    kind = record['record_type']
    missing = []
    shape = geometry()['shapes'].get(fact_value(record.get('native_shape_id')))
    type_label = (
        shape.get('module_type') if shape else fact_value(record.get('module_type'))
    )
    secondary = ''
    if kind == 'MODULE':
        title = 'Modul Typ ' + type_label if type_label else 'Modul · Typ fehlt'
        if not shape:
            missing.append('Form fehlt')
        main = [
            stat_text(record.get('main_stats', {}).get(key, {}), catalog)
            or label + ' unbekannt'
            for key, label in [('STAT_ATK', 'ANG'), ('STAT_HP', 'LP')]
        ]
    else:
        ident = fact_value(record.get('ark_id' if kind == 'ARK' else 'set_id'))
        data = (
            catalog.get('Arks', [])
            + evidence()['current_arks']
            + evidence()['legacy_arks']
            if kind == 'ARK'
            else evidence()['current_sets'] + evidence()['legacy_sets']
        )
        key, field = ('ArkID', 'ArkName') if kind == 'ARK' else ('SetID', 'SetName')
        row = next((r for r in data if r.get(key) == ident), {})
        fallback = row.get(field) or (
            'Ark nicht angegeben' if kind == 'ARK' else 'Set nicht angegeben'
        )
        pair = name_pair(
            'ARK' if kind == 'ARK' else 'SET', ident, fallback, catalog=catalog
        )
        title, secondary = pair['primary'], pair['secondary']
        main = [stat_text(record.get('main_stat', {}), catalog) or 'Hauptwert fehlt']
    subs = [
        text for row in record.get('substats', []) if (text := stat_text(row, catalog))
    ]
    if kind != 'ARK' and len(subs) < len(record.get('substats', [])):
        missing.append('Nebenwerte fehlen noch')
    if kind != 'ARK' and not record.get('substats'):
        missing.append('Nebenwerte fehlen noch')
    if kind == 'ARK':
        ark_type = row.get('ArkType') or 'nicht angegeben'
        mixing = fact_value(record.get('mixing'))
        subs = [
            'Typ '
            + ark_type
            + ' · Mixing '
            + (str(mixing) if mixing is not None else 'unbekannt')
        ]
        secondary_stat = stat_text(record.get('secondary_stat', {}), catalog)
        if secondary_stat:
            subs.append(secondary_stat)
    level = fact_value(record.get('level' if kind == 'ARK' else 'enhancement_level'))
    rarity = fact_value(record.get('rarity')) or '?'
    badge = (
        str(rarity)
        + (' Stufe ' if kind == 'ARK' else ' +')
        + (str(level) if level is not None else '?')
    )
    return {
        'title': title,
        'secondary': secondary,
        'badge': badge,
        'rarity': rarity,
        'main': main,
        'substats': subs,
        'missing': list(dict.fromkeys(missing)),
        'carrier': (carriers or {}).get(record['id'], []),
        'shape': shape['cells'] if shape else [],
        'module_type': type_label,
        'accessible_shape': shape['name'] if shape else 'Form fehlt',
    }


def card_text(data):
    lines = [data['title'] + ' · ' + data['badge']]
    if data['secondary']:
        lines.append(data['secondary'])
    lines.append(' · '.join(data['main']))
    for index in range(0, len(data['substats']), 2):
        lines.append(' · '.join(data['substats'][index : index + 2]))
    lines.extend(data['missing'])
    lines.extend(data['carrier'])
    return '\n'.join(lines)


def distinguish(cards):
    """Disambiguate identical visible pieces without revealing stored IDs."""
    from collections import Counter

    counts = Counter(card_text(data) for data in cards.values())
    seen = Counter()
    for data in cards.values():
        text = card_text(data)
        if counts[text] > 1:
            seen[text] += 1
            data['title'] += ' · Nr. ' + str(seen[text])
    return cards


def card_parts(data):
    return {
        'title': data['title'],
        'secondary': data['secondary'],
        'badge': data['badge'],
        'main': ' · '.join(data['main']),
        'subs': '\n'.join(
            ' · '.join(data['substats'][i : i + 2])
            for i in range(0, len(data['substats']), 2)
        ),
        'notes': ' · '.join(data['missing']),
        'carrier': '\n'.join(data['carrier']),
    }
