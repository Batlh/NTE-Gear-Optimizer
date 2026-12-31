"""Hosted real filter taps while actual card cache keys are still missing."""

from pathlib import Path
import json, os, sys, time

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
ROOT, OUT, FIXTURES = map(Path, sys.argv[1:4])
view, preparation = sys.argv[4:]
source = Path(__file__).with_name('benchmark_windows.py')
raw = source.read_text(encoding='utf-8').split('\napp = Probe()')[0]
sys.argv = [str(source), str(ROOT), str(OUT), str(FIXTURES), 'filters']
ns = {'__file__': str(source), '__name__': '_d5c_filter'}
exec(compile(raw, str(source), 'exec'), ns)
Base, Window = ns['Probe'], ns['Window']
from nte_gear_optimizer_app.inventory_cards import (
    CardIndex,
    card,
    card_text,
    card_parts,
    distinguish,
    equipped_index,
)
from nte_gear_optimizer_app.game_names import selected_language
from nte_gear_optimizer_app import console_plans as C
from nte_gear_optimizer_app.console_presentation import ConsolePresentation
from kivy.core.text import Label as CoreLabel
from kivy.metrics import dp, sp
from nte_gear_optimizer_app.inventory_row_geometry import wrapped_lines

ACTIVE = None
original_get = CardIndex.get


def traced_get(self, record, catalog, *args, **kwargs):
    language = kwargs.get('language') or selected_language()
    cold = (
        self.catalog is not catalog
        or (record['id'], record.get('checksum'), language) not in self.cache
    )
    started = time.perf_counter()
    result = original_get(self, record, catalog, *args, **kwargs)
    if (
        cold
        and ACTIVE is not None
        and self is getattr(getattr(ACTIVE, 'inventory_menu', None), 'card_index', None)
    ):
        ACTIVE.cold_gets.setdefault(record['id'], []).append(
            (time.perf_counter() - started) * 1000
        )
    return result


CardIndex.get = traced_get


def uncached_stride(cards, width):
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
    heights = []
    for data in cards.values():
        parts = card_parts(data)
        available = max(dp(1), width - (dp(64) if data['shape'] else dp(12)) - dp(12))
        height = dp(20)
        badge = fonts['badge'].get_extents(parts['badge'])[0]
        for name in ('title', 'secondary', 'main', 'subs', 'notes', 'carrier'):
            if not parts[name]:
                continue
            width_for = max(
                dp(1), available - (badge + dp(8) if name == 'title' else 0)
            )
            height += wrapped_lines(
                parts[name], width_for, lambda text: fonts[name].get_extents(text)[0]
            ) * fonts[name].get_extents('Ag')[1] + dp(4)
        heights.append(height)
    return max(dp(144), max(heights, default=dp(144))) + dp(4)


class Probe(Base):
    def build(self):
        global ACTIVE
        ACTIVE = self
        self.cold_gets = {}
        self.filters = []
        self.filter_pending = None
        return super().build()

    def seed(self, group):
        return super().seed('C')

    def on_start(self):
        super().on_start()
        self.filter_original_flip = Window.flip
        Window.flip = self.filter_flip
        Window.bind(on_touch_down=self.filter_touch)

    def selector(self):
        return (
            self.inventory_menu.console.selector
            if view == 'console'
            else self.active_selector[2]
            if self.active_selector
            else None
        )

    def snapshot_ready(self):
        index = self.inventory_menu.card_index
        ready = (
            len(self.all_keys.intersection(index.cache))
            if index.catalog is self.vm.catalog
            else 0
        )
        prep = getattr(self.inventory_menu, 'card_preparer', None)
        return {
            'total': len(self.all_keys),
            'ready': ready,
            'pending': len(self.all_keys) - ready,
            'background_visited': getattr(prep, 'cursor', None),
        }

    def filter_touch(self, window, touch):
        p = self.filter_pending
        if p is not None and p['touch'] is None:
            p['touch'] = time.perf_counter()
            p['readiness_at_tap'] = self.snapshot_ready()
            keys = set(self.inventory_menu.card_index.cache)
            p['missing_required_ids'] = [
                identifier
                for identifier in p['expected_ids']
                if self.keys_by_id[identifier] not in keys
            ]

    def filter_flip(self, *args, **kwargs):
        p = self.filter_pending
        ready = False
        if p is not None and p['touch'] is not None:
            selector = self.selector()
            if (
                selector is not None
                and hasattr(selector, 'cards')
                and tuple(selector.entries) == tuple(p['expected_entries'])
            ):
                correct_type = (
                    self.inventory_menu.console.type_filter
                    if view == 'console'
                    else self.inventory_menu.module_filter
                )
                ready = (
                    correct_type == p['type']
                    and abs(selector.stride - p['expected_stride']) <= 0.01
                )
                rendered = selector.rendered_rows()
                ready = (
                    ready
                    and bool(rendered)
                    and all(identifier in p['cards'] for identifier, _, _ in rendered)
                )
                if ready:
                    for identifier, _, row in rendered:
                        expected = card_parts(p['cards'][identifier])
                        ready &= all(
                            label.text == expected[name]
                            and (
                                not expected[name]
                                or label.texture is not None
                                and label.texture.id > 0
                                and label._label.text == expected[name]
                            )
                            for name, label in row.parts.items()
                        )
        result = self.filter_original_flip(*args, **kwargs)
        if ready:
            p['output_ms'] = (time.perf_counter() - p['touch']) * 1000
            p['readiness_at_output'] = self.snapshot_ready()
            self.filters.append(
                {k: v for k, v in p.items() if k not in ('cards', 'expected_entries')}
            )
            self.filter_pending = None
        return result

    def expected(self, kind):
        inventory = self.inventory_menu
        records = inventory.store.records
        archived = inventory.store.archived
        if view == 'console':
            p = ConsolePresentation(self.vm.catalog)
            c = inventory.console
            rows = p.rows(c.plan, records, archived, c.shape_filter, kind)
            entries = p.entries(rows, c.selected)
            cards = p.cards
        else:
            carriers = equipped_index(
                inventory.store.all_records(), self.vm.catalog, archived
            )
            all_cards = {
                r['id']: card(r, self.vm.catalog, carriers)
                for r in records
                if r['record_type'] == 'MODULE' and r['id'] not in archived
            }
            cards = distinguish(
                {
                    key: data
                    for key, data in all_cards.items()
                    if kind is None or data['module_type'] == kind
                }
            )
            entries = [(card_text(data), key) for key, data in cards.items()]
        return entries, cards, uncached_stride(cards, self.selector().width)

    def select_console_type(self, kind):
        c = self.inventory_menu.console
        x, y = c.plan_button.to_window(c.plan_button.center_x, c.plan_button.center_y)
        yield from self.tap(x, y)
        yield from self.wait(
            lambda: self.active_debug and 'Typ filtern' in self.active_debug[1],
            'Real plan actions',
        )
        button = self.active_debug[1]['Typ filtern']
        x, y = button.to_window(button.center_x, button.center_y)
        yield from self.tap(x, y)
        yield from self.wait(
            lambda: self.active_selector is not None and bool(self.selector_rows),
            'Real type chooser',
        )
        target = next(w for value, _, w in self.selector_rows if value == kind)
        return target

    def scenarios(self):
        yield 0.3
        inventory = self.inventory_menu
        prep = getattr(inventory, 'card_preparer', None)
        if preparation == 'paused' and prep is not None:
            real_busy = prep.busy
            prep.busy = lambda: real_busy() or prep.cursor >= 8
        inventory.module_filter = 'II'
        inventory.console.type_filter = 'II'
        inventory.ensure(lambda: None)
        yield from self.wait(
            lambda: inventory.store is not None and not inventory.loading,
            'Loaded C',
            60,
        )
        data = [r for r in inventory.store.records if r['record_type'] == 'MODULE']
        language = selected_language()
        self.keys_by_id = {r['id']: (r['id'], r['checksum'], language) for r in data}
        self.all_keys = set(self.keys_by_id.values())
        assert len(data) == 2000
        if view == 'console':
            yield from self.ensure_console()
        else:
            inventory.show_list('MODULE')
            yield from self.wait(
                lambda: self.active_selector is not None and bool(self.selector_rows),
                'Initial complete type II list',
            )
        for n, kind in enumerate(('III', 'IV', 'II', None)):
            # Compute the old, uncached oracle before timing. No label widget,
            # texture or framebuffer is produced by this preparation.
            entries, cards, stride = self.expected(kind)
            if view == 'console':
                target = yield from self.select_console_type(kind)
            else:
                from kivy.uix.button import Button

                label = 'Alle' if kind is None else 'Typ ' + kind
                target = next(
                    w
                    for w in self.active_selector[1].walk()
                    if isinstance(w, Button) and w.text == label
                )
            self.filter_pending = {
                'type': kind,
                'touch': None,
                'expected_ids': [value for _, value in entries],
                'expected_entries': entries,
                'cards': cards,
                'expected_stride': stride,
            }
            x, y = target.to_window(target.center_x, target.center_y)
            yield from self.tap(x, y)
            deadline = time.perf_counter() + 5
            while self.filter_pending is not None:
                assert time.perf_counter() < deadline, (
                    'Complete correct filtered output absent'
                )
                yield 0.01
            if n == 0 and prep is not None:
                assert self.filters[-1]['readiness_at_tap']['pending'] > 0, (
                    'Run does not count: no cards pending at first real III tap'
                )
            assert tuple(self.selector().entries) == tuple(entries)
        if prep is not None:
            if preparation == 'paused':
                prep.busy = real_busy
            yield from self.wait(
                lambda: prep.cursor == len(prep.records),
                'Preparation eventually visits every record exactly once',
                90,
            )
            assert self.snapshot_ready()['pending'] == 0
        self.result_extra = {
            'filters': self.filters,
            'view': view,
            'preparation': preparation,
            'cold_gets_ms': self.cold_gets,
            'actual_missing_keys_not_cursor': True,
        }

    def finish(self):
        global ACTIVE
        ACTIVE = None
        self.result.update(getattr(self, 'result_extra', {}))
        self.result['filter_samples_partial'] = self.filters
        self.result['filter_pending'] = self.filter_pending
        if self.filter_pending is not None:
            self.result['filter_pending'] = {
                k: v
                for k, v in self.filter_pending.items()
                if k not in ('cards', 'expected_entries')
            }
        Window.flip = self.filter_original_flip
        Window.unbind(on_touch_down=self.filter_touch)
        super().finish()


app = Probe()
app.run()
assert app.result['status'] == 'PASS', 'See retained filter result.json: ' + str(OUT)
