"""Frozen 2D-1c row text reference, copied before cache refactor."""

from nte_gear_optimizer_app import console_plans as C
from nte_gear_optimizer_app.inventory_codec import fact_value
from nte_gear_optimizer_app.inventory_canonical import display_number


def entries(rows, plan, selected=None):
    entries = []
    for r in rows:
        rec = r['record']
        shape = C.geometry()['shapes'].get(r['shape_id'])
        name = shape['name'] if shape else 'Form ergänzen'
        rarity = fact_value(rec['rarity']) or '?'
        level = fact_value(rec['enhancement_level'])
        level = '?' if level is None else str(level)
        values = []
        for key, short in [('STAT_ATK', 'ANG'), ('STAT_HP', 'LP')]:
            value = fact_value(rec['main_stats'][key]['value'])
            values.append(
                short + ' ' + ('?' if value is None else display_number(value))
            )
        state = (
            'im Plan'
            if C.placement(plan, rec['id'])
            else 'passt noch'
            if r['fits']
            else 'kein Platz'
        )
        if rec['id'] == selected:
            state = 'Gewählt · ' + state
        if r['equipped_here']:
            state = 'hier ausgerüstet · ' + state
        entries.append(
            (
                name
                + ' · '
                + rarity
                + ' +'
                + level
                + '\n'
                + ' / '.join(values)
                + ' · '
                + state,
                rec['id'],
            )
        )
    return entries
