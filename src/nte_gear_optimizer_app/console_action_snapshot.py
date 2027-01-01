"""Placement-only display delta. All legality remains in console_plans."""

from . import console_plans as C
from .game_names import selected_language
from .inventory_cards import card_text


class ConsoleActionSnapshot:
    def __init__(
        self,
        presentation,
        rows,
        entries,
        plan,
        records,
        archived,
        shape_filter,
        type_filter,
        selected,
    ):
        self.presentation = presentation
        self.records, self.archived = records, archived
        self.catalog = presentation.catalog
        self.language = selected_language()
        self.fixed = (
            plan['id'],
            plan['character_id'],
            plan['mask_id'],
            shape_filter,
            type_filter,
        )
        self.rows, self.entries = rows, list(entries)
        self.positions = {row['record']['id']: i for i, row in enumerate(rows)}
        self.rows_by_id = {row['record']['id']: row for row in rows}
        self.all_records = {row['id']: row for row in records}
        self.shapes = {}
        for row in rows:
            self.shapes.setdefault(row['shape_id'], set()).add(row['record']['id'])
        self.available = {
            shape: bool(C.possible_places(plan, '@availability', shape))
            for shape in self.shapes
        }
        self.placed = {row['item_id'] for row in plan['placements']}
        self.selected = selected

    def matches(self, plan, records, archived, shape_filter, type_filter):
        return (
            records is self.records
            and archived is self.archived
            and self.catalog is self.presentation.catalog
            and self.language == selected_language()
            and self.fixed
            == (
                plan['id'],
                plan['character_id'],
                plan['mask_id'],
                shape_filter,
                type_filter,
            )
        )

    def update(self, plan, selected):
        p = self.presentation
        placed = {row['item_id'] for row in plan['placements']}
        dirty = self.placed | placed | {self.selected, selected}
        available = {
            shape: bool(C.possible_places(plan, '@availability', shape))
            for shape in self.shapes
        }
        for shape, ids in self.shapes.items():
            if self.available[shape] != available[shape]:
                dirty.update(ids)
        changed = set()
        for identifier in dirty:
            position = self.positions.get(identifier)
            if position is None:
                continue
            row = self.rows[position]
            shape = row['shape_id']
            fits = (
                bool(C.possible_places(plan, identifier, shape))
                if identifier in placed
                else available[shape]
            )
            row = {**row, 'fits': fits}
            self.rows[position] = row
            self.rows_by_id[identifier] = row
            base_key, base, title = p.cached_bases[position]
            state = (
                'im Plan'
                if identifier in placed
                else 'passt noch'
                if fits
                else 'kein Platz'
            )
            if identifier == selected:
                state = 'Gewählt · ' + state
            equipped = row['equipped_here'] and not base['carrier']
            key = (base_key, title, state, equipped)
            cached = p.final_cache.get(identifier)
            if cached is None or cached[0] != key:
                card = {**base, 'title': title, 'missing': list(base['missing'])}
                if equipped:
                    card['missing'].append('hier ausgerüstet')
                card['missing'].append(state)
                cached = (key, card, card_text(card))
                p.final_cache[identifier] = cached
                changed.add(identifier)
            p.cards[identifier] = cached[1]
            p.height_keys[identifier] = cached[0]
            self.entries[position] = (cached[2], identifier)
        self.placed, self.available, self.selected = placed, available, selected
        p.placed_ids = placed
        # Delta mutates cached_rows in place: its old full-plan key is no longer
        # valid, including when a later full refresh returns to an earlier plan.
        # The next delta still uses this snapshot without scanning the inventory.
        p.rows_key = None
        p.preparation_stats = {
            'base_prepared': 0,
            'cards_changed': len(changed),
            'cards_reused': len(self.rows) - len(changed),
        }
        return tuple(self.entries), changed
