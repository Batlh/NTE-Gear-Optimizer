"""Bounded native card pool; data and geometry are prepared outside scrolling."""

from time import perf_counter
from kivy.core.text import Label as CoreLabel
from kivy.metrics import dp, sp
from kivy.uix.label import Label
from .inventory_selector import InventorySelector
from .inventory_row_geometry import wrapped_lines
from .inventory_cards import card_parts
from .recycled_selector import SelectorRow
from .shape_glyph import ShapeGlyph
from .card_geometry_cache import DisplayMemo


def measurement_cache(app):
    catalog = getattr(getattr(app, 'vm', None), 'catalog', None)
    cache = getattr(app, '_inventory_measurements', None)
    if cache is None or cache['catalog'] is not catalog:
        cache = {
            'catalog': catalog,
            'height': DisplayMemo(),
            'line': DisplayMemo(),
            'advance': DisplayMemo(8192),
        }
        app._inventory_measurements = cache
    return cache


class InventoryCardRow(SelectorRow):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.parts = {}
        for name, font, bold in [
            ('title', 16, True),
            ('badge', 15, True),
            ('secondary', 12, False),
            ('main', 15, False),
            ('subs', 12, False),
            ('notes', 12, False),
            ('carrier', 13, False),
        ]:
            label = Label(
                font_name='NTEText',
                font_size=sp(font),
                bold=bold,
                halign='left',
                valign='top',
                size_hint=(None, None),
            )
            self.parts[name] = label
            self.add_widget(label)
        self.parts['carrier'].color = (0.65, 0.87, 0.36, 1)
        self.glyph = ShapeGlyph(size_hint=(None, None), size=(dp(44), dp(44)))
        self.add_widget(self.glyph)
        self._card = None
        self._card_width = None
        self._part_keys = {}
        self.texture_updates = 0
        self.bind(pos=self._positions, size=self._sizes)

    def refresh_view_attrs(self, rv, index, data):
        started = perf_counter()
        updates = self.texture_updates
        # Preserve press identity and all existing real touch/scroll semantics.
        super().refresh_view_attrs(rv, index, {**data, 'text': ''})
        self._card = rv.cards[data['value']]
        card = self._card
        values = card_parts(card)
        for name, value in values.items():
            self.parts[name].text = value
        self.parts['badge'].color = {
            'S': (1, 0.77, 0.31, 1),
            'A': (0.78, 0.57, 0.92, 1),
            'B': (0.38, 0.73, 1, 1),
        }.get(card['rarity'], (1, 1, 1, 1))
        if self.glyph.cells != card['shape']:
            self.glyph.cells = card['shape']
            self.glyph.redraw()
        self._sizes()
        if getattr(rv, 'performance', None) is not None:
            rv.performance.record(
                'inventory_card_row_fill',
                started,
                texture_updates=self.texture_updates - updates,
            )
        return self

    def _sizes(self, *_, force=False):
        if self._card is None:
            return
        for name, font in [
            ('title', 16),
            ('badge', 15),
            ('secondary', 12),
            ('main', 15),
            ('subs', 12),
            ('notes', 12),
            ('carrier', 13),
        ]:
            self.parts[name].font_size = sp(font)
        self._row_style = (sp(18), dp(1))
        gutter = dp(64) if self._card['shape'] else dp(12)
        width = max(dp(1), self.width - gutter - dp(12))
        badge = self.parts['badge']
        for name in ['badge', 'title', 'secondary', 'main', 'subs', 'notes', 'carrier']:
            label = self.parts[name]
            available = (
                None
                if name == 'badge'
                else max(dp(1), width - (badge.width + dp(8) if name == 'title' else 0))
            )
            key = (
                label.text,
                available,
                label.font_name,
                label.font_size,
                label.bold,
                label.italic,
            )
            if key != self._part_keys.get(name):
                label.text_size = (available, None)
                label.texture_update()
                label.size = (
                    label.texture_size[0] if name == 'badge' else available,
                    label.texture_size[1] if label.text else 0,
                )
                self._part_keys[name] = key
                self.texture_updates += 1
        self._positions()

    def _positions(self, *_):
        if self._card is None:
            return
        gutter = dp(64) if self._card['shape'] else dp(12)
        y = self.top - dp(10)
        for name in ['title', 'secondary', 'main', 'subs', 'notes', 'carrier']:
            label = self.parts[name]
            label.pos = (self.x + gutter, y - label.height)
            if label.text:
                y -= label.height + dp(4)
        badge = self.parts['badge']
        badge.pos = (
            self.right - dp(12) - badge.width,
            self.top - dp(10) - badge.height,
        )
        self.glyph.pos = (self.x + dp(10), self.center_y - dp(22))


class InventoryCardSelector(InventorySelector):
    measure_text_geometry = False

    def __init__(
        self,
        entries,
        current,
        callback,
        debug=None,
        *,
        cards,
        display_cache=None,
        **kwargs,
    ):
        self.cards = cards
        self.card_versions = {}
        self._card_geometry = None
        cache = display_cache or {
            'height': DisplayMemo(),
            'line': DisplayMemo(),
            'advance': DisplayMemo(8192),
        }
        self._height_cache = cache['height']
        self._line_cache = cache['line']
        self._advance_cache = cache['advance']
        self._fonts_key = None
        self._active_height_style = None
        self._active_card_heights = {}
        from .card_height_index import CardHeightIndex

        self._height_index = CardHeightIndex()
        self._changed_card_ids = None
        self.measurement_stats = {'cards_measured': 0, 'cards_reused': 0}
        super().__init__(entries, current, callback, debug, **kwargs)

    def make_row(self):
        return InventoryCardRow(size_hint=(None, None))

    def entry_changed(self, row, index):
        return (
            super().entry_changed(row, index)
            or row._card != self.cards.get(self.entries[index][1])
            or getattr(row, '_row_style', None) != (sp(18), dp(1))
        )

    def restore_anchor(self, anchor):
        positions = getattr(self, 'entry_positions', {})
        index = positions.get(anchor[0]) if anchor is not None else None
        if (
            index is None
            or index >= len(self.entries)
            or self.entries[index][1] != anchor[0]
        ):
            return super().restore_anchor(anchor)
        extent = max(0, len(self.entries) * self.stride - self.height)
        self._anchor_extent = extent
        self.scroll_y = (
            1 - min(1, max(0, (index * self.stride + anchor[1]) / extent))
            if extent
            else 1
        )

    def _geometry(self, *args):
        started = perf_counter()
        if getattr(self, '_pending_anchor', None) is None:
            self._pending_anchor = self.viewport_anchor()
        style = (self.width, sp(18), dp(1))
        key = (style, self.entries)
        if (
            self._changed_card_ids is not None or self._card_geometry != key
        ) and self.width > dp(100):
            if self._fonts_key != style:
                self._fonts = {
                    name: CoreLabel(font_name='NTEText', font_size=sp(size), bold=bold)
                    for name, size, bold in [
                        ('title', 16, True),
                        ('badge', 15, True),
                        ('secondary', 12, False),
                        ('main', 15, False),
                        ('subs', 12, False),
                        ('notes', 12, False),
                        ('carrier', 13, False),
                    ]
                }
                self._fonts_key = style
            fonts = self._fonts
            line_heights = {
                name: font.get_extents('Ag')[1] for name, font in fonts.items()
            }

            def advance(name, text):
                return self._advance_cache.get(
                    (style, name, text), lambda: fonts[name].get_extents(text)[0]
                )

            def height_for(texts, has_shape):
                gutter = dp(64) if has_shape else dp(12)
                width = max(dp(1), self.width - gutter - dp(12))
                badge_width = advance('badge', texts['badge'])
                height = dp(20)
                for name in ['title', 'secondary', 'main', 'subs', 'notes', 'carrier']:
                    if not texts[name]:
                        continue
                    available = max(
                        dp(1), width - (badge_width + dp(8) if name == 'title' else 0)
                    )
                    line_key = (style, name, texts[name], available)
                    count = self._line_cache.get(
                        line_key,
                        lambda name=name, available=available: wrapped_lines(
                            texts[name], available, lambda text: advance(name, text)
                        ),
                    )
                    height += count * line_heights[name] + dp(4)
                return height

            before = self._height_cache.misses
            incremental = (
                self._changed_card_ids is not None
                and self._active_height_style == style
            )
            heights = []
            if self._active_height_style != style:
                self._active_card_heights = {}
                self._active_height_style = style
            active_heights = self._active_card_heights if incremental else {}
            items = (
                (
                    (identifier, self.cards[identifier])
                    for identifier in self._changed_card_ids
                    if identifier in self.cards
                )
                if incremental
                else self.cards.items()
            )
            for identifier, data in items:
                version = self.card_versions.get(identifier)
                previous = self._active_card_heights.get(identifier)
                if (
                    version is not None
                    and previous is not None
                    and previous[0] is version
                ):
                    heights.append(previous[1])
                    active_heights[identifier] = previous
                    continue
                if version is not None:
                    # Supplied only by ConsolePresentation: it binds checksum,
                    # language, catalog, carriers, duplicate title and state.
                    # Avoid even preparing text for unchanged cards.
                    height_key = (style, 'console_version', version)

                    def calculate_height(data=data):
                        return height_for(card_parts(data), bool(data['shape']))
                else:
                    texts = card_parts(data)
                    height_key = (style, tuple(texts.items()), bool(data['shape']))

                    def calculate_height(texts=texts, data=data):
                        return height_for(texts, bool(data['shape']))

                height = self._height_cache.get(height_key, calculate_height)
                heights.append(height)
                if version is not None:
                    active_heights[identifier] = (version, height)
            self._active_card_heights = active_heights
            measured = self._height_cache.misses - before
            self.measurement_stats = {
                'cards_measured': measured,
                'cards_reused': len(self.cards) - measured,
            }
            if incremental:
                self._height_index.update(
                    {
                        identifier: active_heights[identifier][1]
                        for identifier in self._changed_card_ids
                        if identifier in active_heights
                    }
                )
            else:
                self._height_index.replace(
                    {
                        identifier: value[1]
                        for identifier, value in active_heights.items()
                    }
                )
                # Non-versioned inventory cards also need their measured heights.
                if len(active_heights) != len(self.cards):
                    self._height_index.replace(dict(zip(self.cards, heights)))
            self._changed_card_ids = None
            self.stride = max(dp(144), self._height_index.maximum(dp(144))) + dp(4)
            self._card_geometry = key
        super()._geometry(*args)
        if self.performance is not None:
            self.performance.record(
                'inventory_card_geometry', started, **self.measurement_stats
            )
