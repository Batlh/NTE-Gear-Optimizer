"""Bounded native card pool; data and geometry are prepared outside scrolling."""

from kivy.core.text import Label as CoreLabel
from kivy.metrics import dp, sp
from kivy.uix.label import Label
from .inventory_selector import InventorySelector
from .inventory_row_geometry import wrapped_lines
from .inventory_cards import card_parts
from .recycled_selector import SelectorRow
from .shape_glyph import ShapeGlyph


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
        self.bind(pos=self._positions, size=self._sizes)

    def refresh_view_attrs(self, rv, index, data):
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
        self.glyph.cells = card['shape']
        self.glyph.redraw()
        self._sizes(force=True)
        return self

    def _sizes(self, *_, force=False):
        if self._card is None:
            return
        gutter = dp(64) if self._card['shape'] else dp(12)
        key = (self.width, gutter)
        if force or key != self._card_width:
            self._card_width = key
            width = max(dp(1), self.width - gutter - dp(12))
            badge = self.parts['badge']
            badge.text_size = (None, None)
            badge.texture_update()
            badge.size = badge.texture_size
            for name, label in self.parts.items():
                if name == 'badge':
                    continue
                label.text_size = (
                    max(dp(1), width - (badge.width + dp(8) if name == 'title' else 0)),
                    None,
                )
                label.texture_update()
                label.size = (
                    label.text_size[0],
                    label.texture_size[1] if label.text else 0,
                )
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

    def __init__(self, entries, current, callback, debug=None, *, cards, **kwargs):
        self.cards = cards
        self._card_geometry = None
        super().__init__(entries, current, callback, debug, **kwargs)

    def make_row(self):
        return InventoryCardRow(size_hint=(None, None))

    def _geometry(self, *args):
        key = (self.width, sp(18), self.entries)
        if self._card_geometry != key and self.width > dp(100):
            fonts = {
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
            caches = {name: {} for name in fonts}
            line_heights = {
                name: font.get_extents('Ag')[1] for name, font in fonts.items()
            }
            line_counts = {}

            def advance(name, text):
                cache = caches[name]
                if text not in cache:
                    cache[text] = fonts[name].get_extents(text)[0]
                return cache[text]

            heights = []
            for data in self.cards.values():
                texts = card_parts(data)
                gutter = dp(64) if data['shape'] else dp(12)
                width = max(dp(1), self.width - gutter - dp(12))
                badge_width = advance('badge', texts['badge'])
                height = dp(20)
                for name in ['title', 'secondary', 'main', 'subs', 'notes', 'carrier']:
                    if not texts[name]:
                        continue
                    available = max(
                        dp(1), width - (badge_width + dp(8) if name == 'title' else 0)
                    )
                    line_key = (name, texts[name], available)
                    if line_key not in line_counts:
                        line_counts[line_key] = wrapped_lines(
                            texts[name],
                            available,
                            lambda text, name=name: advance(name, text),
                        )
                    height += line_counts[line_key] * line_heights[name] + dp(4)
                heights.append(height)
            self.stride = max(dp(144), max(heights, default=dp(144))) + dp(4)
            self._card_geometry = key
        super()._geometry(*args)
