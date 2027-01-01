"""Hosted real OS releases: saved identity hint and reset scroll position."""

from pathlib import Path
import json, os, sys

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
source = Path('ci/phase2d5c/selection_windows.py').resolve()
raw = source.read_text(encoding='utf-8').split('\napp = Probe()')[0]
raw = raw.replace('build/d5c_selection_windows', 'build/d5d_selection_windows')
ns = {'__file__': str(source), '__name__': '_d5d_selection'}
exec(compile(raw, str(source), 'exec'), ns)
Base = ns['Probe']
snapshot = ns['snapshot']
out = ns['out']


class Probe(Base):
    def action_named(self, label):
        yield from self.wait(
            lambda: self.active_debug and label in self.active_debug[1], label
        )
        button = self.active_debug[1][label]
        scroll = self.active_debug_scroll
        if scroll is not None:

            def visible():
                sx, sy = scroll.to_window(*scroll.pos)
                x, y = button.to_window(button.center_x, button.center_y)
                return (
                    sx + 2 < x < sx + scroll.width - 2
                    and sy + 12 < y < sy + scroll.height - 12
                )

            for attempt in range(4):
                if visible():
                    break
                sx, sy = scroll.to_window(*scroll.pos)
                _, y = button.to_window(button.center_x, button.center_y)
                low, high = sy + 0.2 * scroll.height, sy + 0.8 * scroll.height
                start, end = (low, high) if y < sy + 12 else (high, low)
                yield from self.drag(
                    (sx + 0.8 * scroll.width, start), (sx + 0.8 * scroll.width, end)
                )
                yield from self.wait(
                    lambda: not self.warmup_busy(),
                    'Settings action scroll reaches actual stillstand',
                )
            assert visible(), (
                'Action must be visibly reachable before one OS click',
                label,
            )
        sequence = max(
            (event.get('seq', 0) for event in self.debug.trace.events), default=0
        )
        self.click(button)
        yield from self.wait(
            lambda: any(
                event.get('seq', 0) > sequence and event.get('event') == 'motion_end'
                for event in self.debug.trace.events
            ),
            'Actual released OS click: ' + label,
            3,
        )
        yield 0.05

    def scenarios(self):
        yield 0.3
        from time import perf_counter
        from kivy.clock import Clock
        from nte_gear_optimizer_app.card_preparation import CardPreparation
        from nte_gear_optimizer_app.inventory_cards import CardIndex

        sys.path.insert(0, str(Path.cwd() / 'ci/phase2d5c'))
        from fixtures import records

        stock = records(self.vm.catalog, 'B')
        index = CardIndex()
        slices = []
        events = []
        prep = CardPreparation(
            Clock, self.warmup_busy, index, lambda event, **data: events.append(data)
        )
        tick = prep.tick

        def observed(dt):
            start = perf_counter()
            tick(dt)
            slices.append((perf_counter() - start) * 1000)

        prep.tick = observed
        started = perf_counter()
        prep.start(stock, self.vm.catalog, 'de')
        assert len(prep.records) == 700  # ASSIGNMENT rows intentionally have no card.
        try:
            yield from self.wait(
                lambda: prep.cursor == len(prep.records),
                'Optional preparation completes without hiding any row',
                5,
            )
        finally:
            (out / 'PREPARATION_TRACE.json').write_text(
                json.dumps(
                    {
                        'snapshot': prep.snapshot(),
                        'ticks': len(slices),
                        'slices_ms': slices,
                        'busy': self.warmup_busy(),
                        'active_touches': len(self.active_touches),
                        'observer_active': self.debug.scroll_observer.metrics.current
                        is not None,
                        'events': events,
                    },
                    indent=2,
                )
                + '\n',
                encoding='utf-8',
                newline='\n',
            )
        elapsed = (perf_counter() - started) * 1000
        snap = prep.snapshot()
        assert snap['pending'] == 0 and snap['uncached'] == 0
        self.evidence.append(
            {
                'case': 'T02_REAL_CLOCK_700',
                'status': 'PASS' if elapsed <= 500 and max(slices) <= 8 else 'OPEN',
                'elapsed_ms': elapsed,
                'max_slice_ms': max(slices),
                'slices_ms': slices,
                'ready': snap['ready'],
                'endpoint': 'hosted_UI_Clock_preparation_complete_not_display_time',
            }
        )
        self.vm.choose_character('AKANE')
        self.vm.ark_level = '80'
        self.vm.step = 2
        self.render()
        yield 0.2
        self.persistence.completed_change()
        self.persistence.flush()
        yield from self.wait(
            lambda: all(f.done() for f in self.persistence.futures),
            'Fixture autosave completed',
        )
        store = self.persistence.store
        store.save_named(self.vm, 'Synthetic earlier')
        store.save_named(self.vm, 'Synthetic later')
        before = json.dumps(store.records, sort_keys=True)
        self.scroll.scroll_y = 0
        yield 0.1
        self.click(self.settings_button)
        yield from self.wait(
            lambda: self.active_debug and 'Neuer Vergleich' in self.active_debug[1],
            'Settings',
        )
        yield from self.action_named('Neuer Vergleich')
        yield from self.wait(
            lambda: (
                self.vm.step == 0
                and self.vm.character_id is None
                and all(f.done() for f in self.persistence.futures)
            ),
            'Unchanged saved comparison resets directly',
        )
        yield 0.2
        assert (
            self.persistence_notice.text
            == 'Der vorherige Vergleich ist gespeichert als „Synthetic later“.'
        )
        assert self.scroll.scroll_y == 1
        assert 'Synthetic later' not in json.dumps(self.debug.journal.events())
        assert json.dumps(store.records, sort_keys=True) == before
        self.evidence.append(
            {
                'case': 'D01_SAVED_IDENTITY_HINT_LATEST_AND_TOP',
                'status': 'PASS',
                'scroll_y': self.scroll.scroll_y,
            }
        )
        self.root.export_to_png(str(out / 'saved_hint_at_top.png'))
        # Empty comparisons never require an unnecessary confirmation or name hint.
        self.click(self.settings_button)
        yield from self.wait(
            lambda: self.active_debug and 'Neuer Vergleich' in self.active_debug[1],
            'Settings after reset',
        )
        yield from self.action_named('Neuer Vergleich')
        yield from self.wait(
            lambda: (
                self.active_debug is None
                and all(f.done() for f in self.persistence.futures)
            ),
            'Empty reset has no question',
        )
        yield from self.wait(
            lambda: self.persistence_notice.text == '' and self.scroll.scroll_y == 1,
            'Empty reset callback visibly clears hint and returns to top',
        )
        assert self.persistence_notice.text == '' and self.scroll.scroll_y == 1
        self.evidence.append(
            {'case': 'D01_EMPTY_NO_QUESTION_NO_HINT', 'status': 'PASS'}
        )

        # Exercise cancellation through actual OS clicks; test setup only uses model/store APIs.
        from nte_gear_optimizer_app.comparison_storage import restore, canonical
        from nte_gear_optimizer_app.viewmodel import ComparisonViewModel

        restore(self.vm, snapshot(ComparisonViewModel(self.vm.catalog)))
        self.vm.choose_character('AKANE')
        self.vm.choose_ark('ARK_E8_Q')
        self.vm.ark_level = '80'
        self.vm.step = 2
        self.render()
        self.persistence.completed_change()
        self.persistence.flush()
        yield 0.2
        draft = snapshot(self.vm)
        named = canonical(store.records)
        for cancel in ('button', 'outside'):
            self.click(self.settings_button)
            yield from self.wait(
                lambda: self.active_debug and 'Neuer Vergleich' in self.active_debug[1],
                'Settings for cancellation',
            )
            yield from self.action_named('Neuer Vergleich')
            yield from self.wait(
                lambda: (
                    self.active_debug
                    and 'Ohne Speichern neu beginnen' in self.active_debug[1]
                ),
                'Unsaved draft asks before replacement',
            )
            if cancel == 'outside':
                yield from self.tap_point(ns['Window'].width / 2, 2)
                assert snapshot(self.vm) == draft and canonical(store.records) == named
            yield from self.action_named('Abbrechen')
            assert snapshot(self.vm) == draft and canonical(store.records) == named
            assert store.current['state'] == draft
            yield from self.action_named('Schließen')
            self.evidence.append(
                {'case': 'D01_CANCEL_' + cancel.upper(), 'status': 'PASS'}
            )
        # Invalid empty/long names must retain every input, then a valid save goes through the name field.
        self.click(self.settings_button)
        yield from self.wait(
            lambda: self.active_debug and 'Neuer Vergleich' in self.active_debug[1],
            'Settings before named save',
        )
        yield from self.action_named('Neuer Vergleich')
        yield from self.action_named('Speichern und neu beginnen')
        menu = self.settings_menu
        for raw in ('', 'X' * 41):
            field = menu.name_input
            self.click(field)
            yield from self.wait(lambda: field.focus, 'Name field focused by OS click')
            yield from ns['ns']['paste'](field, raw)
            yield from self.action_named('Speichern')
            yield from self.wait(
                lambda: menu.name_input is not field,
                'Invalid name is rejected without reset',
            )
            assert snapshot(self.vm) == draft and canonical(store.records) == named
            self.evidence.append(
                {'case': 'D01_INVALID_NAME_' + str(len(raw)), 'status': 'PASS'}
            )
        field = menu.name_input
        self.click(field)
        yield from self.wait(
            lambda: field.focus, 'Valid name field focused by OS click'
        )
        yield from ns['ns']['paste'](field, 'Synthetic new saved')
        yield from self.action_named('Speichern')
        yield from self.wait(
            lambda: self.vm.character_id is None and self.vm.step == 0,
            'Successful named save then fresh comparison',
        )
        yield 0.2
        result = next(
            row for row in store.records if row['name'] == 'Synthetic new saved'
        )
        assert result['state'] == draft
        assert canonical([r for r in store.records if r['id'] != result['id']]) == named
        assert self.scroll.scroll_y == 1
        assert 'Synthetic new saved' in self.persistence_notice.text
        self.evidence.append({'case': 'D01_REAL_NAME_SAVE_THEN_NEW', 'status': 'PASS'})
        self.root.export_to_png(str(out / 'named_save_new.png'))


app = Probe()
app.run()
assert app.result['status'] == 'PASS', app.result
