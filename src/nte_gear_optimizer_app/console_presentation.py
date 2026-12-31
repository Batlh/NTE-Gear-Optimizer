"""Checksum-keyed presentation cache; all fit/sum rules remain in console_plans."""

from . import console_plans as C
from .inventory_codec import fact_value
from .inventory_canonical import canonical, display_number


class ConsolePresentation:
    def __init__(self, catalog=None, *, card_index=None):
        self.catalog = catalog or {}
        self._display_catalog = self.catalog
        self._catalog_generation = 1
        self.cards = {}
        from collections import OrderedDict
        from .inventory_cards import CardIndex

        self.card_index = card_index or CardIndex()
        self.card_cache = OrderedDict()
        self.final_cache = OrderedDict()
        self.bases_key = None
        self.cached_bases = []
        self.height_keys = {}
        self.preparation_stats = {
            'base_prepared': 0,
            'cards_changed': 0,
            'cards_reused': 0,
        }
        self.carriers = {}
        self.titles = {}
        self.rows_key = self.summary_key = None
        self.cached_rows = []
        self.cached_summary = None
        self.bound_bases_key = None
        self.carriers_key = None

    def _sync_catalog(self):
        if self.catalog is not self._display_catalog:
            self._display_catalog = self.catalog
            self._catalog_generation += 1

    def rows(self, plan, records, archived=(), shape_filter=None, type_filter=None):
        from .game_names import selected_language

        self._sync_catalog()
        key = (
            self._catalog_generation,
            selected_language(),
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
            from .inventory_cards import equipped_index

            carriers_key = (key[0], key[1], key[3], key[4])
            if carriers_key != self.carriers_key:
                self.carriers = equipped_index(records, self.catalog, archived)
                live = {r['id'] for r in records}
                self.titles = {k: v for k, v in self.titles.items() if k in live}
                self.carriers_key = carriers_key
            self.placed_ids = {p['item_id'] for p in plan['placements']}
            # module_rows sorts only by shape availability, equipped character
            # and record ID. Placement/fit changes never reorder its base rows.
            self.bound_bases_key = (key[0], key[1], plan['character_id'], *key[3:])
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
        from .inventory_cards import card_text
        from .game_names import selected_language

        language = selected_language()
        self._sync_catalog()
        stats = {'base_prepared': 0, 'cards_changed': 0, 'cards_reused': 0}
        source_key = (
            ('bound_rows', self.bound_bases_key)
            if (rows is self.cached_rows and self.bound_bases_key is not None)
            else (
                language,
                self._catalog_generation,
                tuple(
                    (
                        row['record']['id'],
                        row['record']['checksum'],
                        tuple(self.carriers.get(row['record']['id'], [])),
                    )
                    for row in rows
                ),
            )
        )
        if source_key != self.bases_key:
            self.cached_bases = self.prepare_bases(rows, language, stats)
            self.bases_key = source_key
        prepared, result, height_keys = {}, [], {}
        for row, (base_key, base, title) in zip(rows, self.cached_bases):
            identifier = row['record']['id']
            state = (
                'im Plan'
                if identifier in self.placed_ids
                else 'passt noch'
                if row['fits']
                else 'kein Platz'
            )
            if identifier == selected:
                state = 'Gewählt · ' + state
            equipped = row['equipped_here'] and not base['carrier']
            key = (base_key, title, state, equipped)
            cached = self.final_cache.get(identifier)
            if cached is None or cached[0] != key:
                data = {**base, 'title': title, 'missing': list(base['missing'])}
                if equipped:
                    data['missing'].append('hier ausgerüstet')
                data['missing'].append(state)
                cached = (key, data, card_text(data))
                self.final_cache[identifier] = cached
                stats['cards_changed'] += 1
            else:
                stats['cards_reused'] += 1
            self.final_cache.move_to_end(identifier)
            while len(self.final_cache) > 4096:
                self.final_cache.popitem(last=False)
            prepared[identifier] = cached[1]
            height_keys[identifier] = cached[0]
            result.append((cached[2], identifier))
        self.cards = prepared
        self.height_keys = height_keys
        self.preparation_stats = stats
        return result

    def prepare_bases(self, rows, language, stats):
        from collections import Counter
        from .inventory_cards import card_text

        bases, counts = [], Counter()
        for row in rows:
            record = row['record']
            identifier = record['id']
            key = (
                record['checksum'],
                tuple(self.carriers.get(identifier, [])),
                language,
                self._catalog_generation,
            )
            old = self.card_cache.get(identifier)
            if old is None or old[0] != key:
                base = self.card_index.get(
                    record, self.catalog, self.carriers, language=language
                )
                old = (key, base, card_text(base))
                self.card_cache[identifier] = old
                stats['base_prepared'] += 1
            self.card_cache.move_to_end(identifier)
            while len(self.card_cache) > 4096:
                self.card_cache.popitem(last=False)
            counts[old[2]] += 1
            bases.append((row, old))
        seen = Counter()
        numbered = []
        for _, (base_key, base, base_text) in bases:
            title = base['title']
            if counts[base_text] > 1:
                seen[base_text] += 1
                title += ' · Nr. ' + str(seen[base_text])
            numbered.append((base_key, base, title))
        return numbered
