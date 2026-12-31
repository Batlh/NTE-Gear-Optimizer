"""Inventory-only fixed widget pool; viewport motion never requests a layout."""

from math import ceil, floor
from weakref import ref
from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.core.text import Label as CoreLabel
from .inventory_row_geometry import row_height
from kivy.uix.widget import Widget
from .responsive_scroll import ResponsiveScrollView
from .recycled_selector import SelectorRow


def visible_indexes(count, height, stride, scroll_y):
    extent = max(0, count * stride - height)
    first = (
        max(0, min(count - 1, floor(extent * (1 - min(1, max(0, scroll_y))) / stride)))
        if count
        else 0
    )
    return tuple(
        range(max(0, first - 1), min(count, first + ceil(height / stride) + 2))
    )


class InventorySelector(ResponsiveScrollView):
    measure_text_geometry = True
    bounded_pool = True
    raster_enabled = False

    def __init__(self, entries, current, callback, debug=None, **kwargs):
        self.trace = debug.trace if debug else None
        self.performance = debug.performance if debug else None
        self.render_variants = getattr(debug, 'variants', None) if debug else None
        self.select_callback = callback
        self.entries = tuple(entries)
        self.current = current
        self.geometry_active = False
        self._anchor_extent = None
        self._text_geometry = None
        self.row_caches = []
        self.pool = []
        self.rows = {}
        self.pool_stats = {
            'constructed': 0,
            'rebinds': 0,
            'viewport_updates': 0,
            'unchanged_viewport': 0,
            'geometry_updates': 0,
        }
        self.minimum_row_height = dp(88 if any('\n' in n for n, _ in entries) else 52)
        self.stride = self.minimum_row_height + dp(4)
        super().__init__(do_scroll_x=False, **kwargs)
        self.layout_manager = Widget(size_hint=(None, None))
        self.add_widget(self.layout_manager)
        self._geometry_trigger = Clock.create_trigger(self._geometry, -1)
        self.bind(size=self._geometry_trigger, scroll_y=self._viewport_changed)
        self._geometry_trigger()

    def make_row(self):
        return SelectorRow(size_hint=(None, None))

    def viewport_anchor(self):
        if not self.entries:
            return None
        # A parent resize changes height before the deferred geometry callback.
        # Its existing scroll fraction still belongs to the last drawn extent.
        extent = getattr(self, '_anchor_extent', None)
        if extent is None:
            extent = max(0, len(self.entries) * self.stride - self.height)
        offset = extent * (1 - min(1, max(0, self.scroll_y)))
        index = min(len(self.entries) - 1, max(0, floor(offset / self.stride)))
        return self.entries[index][1], offset - index * self.stride

    def restore_anchor(self, anchor):
        if anchor is None:
            return
        index = next(
            (i for i, (_, value) in enumerate(self.entries) if value == anchor[0]), None
        )
        if index is not None:
            extent = max(0, len(self.entries) * self.stride - self.height)
            self._anchor_extent = extent
            self.scroll_y = (
                1 - min(1, max(0, (index * self.stride + anchor[1]) / extent))
                if extent
                else 1
            )

    def entry_changed(self, row, index):
        name, value = self.entries[index]
        return getattr(row, '_nte_entry_signature', None) != (
            name,
            value,
            value == self.current,
        )

    def _geometry(self, *args):
        anchor = getattr(self, '_pending_anchor', None)
        self._pending_anchor = None
        self.geometry_active = True
        self.pool_stats['geometry_updates'] += 1
        key = (self.width, sp(14))
        if (
            self.measure_text_geometry
            and self._text_geometry != key
            and self.width > dp(16)
        ):
            font = CoreLabel(font_name='NTEText', font_size=sp(14))
            self.stride = row_height(
                self.entries,
                self.width - dp(16),
                lambda text: font.get_extents(text)[0],
                font.get_extents('Ag')[1],
                self.minimum_row_height,
                dp(16),
            ) + dp(4)
            self._text_geometry = key
        self.layout_manager.size = (
            self.width,
            max(self.height, len(self.entries) * self.stride),
        )
        needed = min(len(self.entries), ceil(self.height / self.stride) + 3)
        while len(self.pool) < needed:
            row = self.make_row()
            self.pool.append(row)
            self.layout_manager.add_widget(row)
            # Keep original live canvas. The retained row-FBO experiment was
            # withdrawn: native Draw/motion results regressed and its strict
            # visual guard failed. An empty cache list is explicit evidence
            # that no experimental capture/replacement is active.
            self.pool_stats['constructed'] += 1
        for row in self.pool:
            row.size = (self.width, self.stride - dp(4))
        self._anchor_extent = max(0, len(self.entries) * self.stride - self.height)
        if anchor is not None:
            self.restore_anchor(anchor)
        self.geometry_active = False
        self._viewport_changed(force=True)

    def _viewport_changed(self, *args, force=False):
        if self.geometry_active:
            return
        self.pool_stats['viewport_updates'] += 1
        desired = visible_indexes(
            len(self.entries), self.height, self.stride, self.scroll_y
        )
        if len(desired) > len(self.pool):
            self._geometry_trigger()
            return
        if not force and tuple(sorted(self.rows)) == desired:
            self.pool_stats['unchanged_viewport'] += 1
            return
        keep = {i: w for i, w in self.rows.items() if i in desired}
        free = [w for w in self.pool if w not in keep.values()]
        owner = ref(self)
        for index in desired:
            row = keep.get(index)
            if row is None or self.entry_changed(row, index):
                if row is None:
                    row = free.pop()
                name, value = self.entries[index]
                row.refresh_view_attrs(
                    self,
                    index,
                    {
                        'value': value,
                        'name': name,
                        'owner': owner,
                        'text': ('✓  ' if value == self.current else '') + name,
                    },
                )
                row._nte_entry_signature = (name, value, value == self.current)
                keep[index] = row
                self.pool_stats['rebinds'] += 1
            row.opacity = 1
            row.disabled = False
            row.pos = (
                0,
                self.layout_manager.height - (index + 1) * self.stride + dp(4),
            )
        for row in free:
            row.press_valid = False
            row.opacity = 0
            row.disabled = True
        self.rows = keep

    def raster_stats(self):
        return {
            key: sum(c.stats[key] for c in self.row_caches)
            for key in ('allocations', 'captures', 'live_fallbacks', 'failures')
        }

    def rendered_rows(self):
        return [(w.value, w.name, w) for _, w in sorted(self.rows.items())]

    def close(self):
        self.select_callback = None
        self.render_variants = None
        self._geometry_trigger.cancel()
        for cache in self.row_caches:
            cache.close()
        for row in self.pool:
            row.press_valid = False
