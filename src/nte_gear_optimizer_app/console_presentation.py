"""Checksum-keyed presentation cache; all fit/sum rules remain in console_plans."""

from . import console_plans as C
from .inventory_codec import fact_value
from .inventory_canonical import canonical, display_number


class ConsolePresentation:
    def __init__(self):
        self.titles = {}
        self.rows_key = self.summary_key = None
        self.cached_rows = []
        self.cached_summary = None

    def rows(self, plan, records, archived=(), shape_filter=None, type_filter=None):
        key = (
            canonical(plan),
            tuple((r['id'], r['checksum']) for r in records),
            frozenset(archived),
            shape_filter,
            type_filter,
        )
        if key != self.rows_key:
            self.cached_rows = C.module_rows(
                plan, records, archived, shape_filter, type_filter
            )
            self.rows_key = key
            self.placed_ids = {p['item_id'] for p in plan['placements']}
            live = {r['id'] for r in records}
            self.titles = {k: v for k, v in self.titles.items() if k in live}
        return self.cached_rows

    def summary(self, plan, records, archived=(), *, checksum_matches=None):
        placed = {p['item_id'] for p in plan['placements']}
        relevant = [r for r in records if r['id'] in placed]
        key = (
            canonical(plan),
            tuple((r['id'], r['checksum']) for r in relevant),
            frozenset(archived),
        )
        if key != self.summary_key:
            self.cached_summary = C.plan_summary(plan, relevant, archived)
            if checksum_matches:
                by_id = {r['id']: r for r in relevant}
                old = {p['item_id']: p['item_checksum'] for p in plan['placements']}
                self.cached_summary['notes'] = [
                    n
                    for n in self.cached_summary['notes']
                    if not (
                        n['status'].startswith('Werte geändert')
                        and n['item_id'] in by_id
                        and checksum_matches(old[n['item_id']], by_id[n['item_id']])
                    )
                ]

            self.summary_key = key
        return self.cached_summary

    def title(self, rec):
        old = self.titles.get(rec['id'])
        if old is not None and old[0] == rec['checksum']:
            return old[1]
        shape = C.geometry()['shapes'].get(fact_value(rec.get('native_shape_id')))
        name = shape['name'] if shape else 'Form ergänzen'
        rarity = fact_value(rec['rarity']) or 'unbekannt'
        level = fact_value(rec['enhancement_level'])
        level = 'unbekannt' if level is None else str(level)
        values = []
        for key, short in [('STAT_ATK', 'ANG'), ('STAT_HP', 'LP')]:
            value = fact_value(rec['main_stats'][key]['value'])
            values.append(
                short + ' ' + ('unbekannt' if value is None else display_number(value))
            )
        result = (
            name + ' · ' + rarity + ' +' + level + '\n' + ' / '.join(values) + ' · '
        )
        self.titles[rec['id']] = (rec['checksum'], result)
        return result

    def entries(self, rows, selected=None):
        result = []
        for row in rows:
            rec = row['record']
            state = (
                'im Plan'
                if rec['id'] in self.placed_ids
                else 'passt noch'
                if row['fits']
                else 'kein Platz'
            )
            if rec['id'] == selected:
                state = 'Gewählt · ' + state
            if row['equipped_here']:
                state = 'hier ausgerüstet · ' + state
            result.append((self.title(rec) + state, rec['id']))
        return result
