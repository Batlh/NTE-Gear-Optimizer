"""CI-only real OS imports, cancellation and selector first-frame observation."""

import json, os, sys, time, threading
from pathlib import Path

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
sys.argv = [__file__, 'prepare']
source = Path(__file__).with_name('c2_inventory_windows.py')
prefix = source.read_text(encoding='utf-8').split('\napp = InventoryProbe()')[0]
prefix = prefix.replace('build/c2_inventory_windows', 'build/c3_import_windows')
prefix = prefix.replace('Phase 2C-2b (CI source test)', 'Phase 2C-3 (CI source test)')
ns = {'__file__': str(source), '__name__': '_c3_native_helpers'}
exec(compile(prefix, str(source), 'exec'), ns)
Parent, base, out, native_dialog = [
    ns[k] for k in ('InventoryProbe', 'base', 'out', 'native_file_dialog')
]


class ImportProbe(Parent):
    def native_import(self, path):
        state = {}
        self.file_dialog_runs.append(state)
        threading.Thread(
            target=native_dialog,
            args=('Inventar importieren', path, state),
            daemon=True,
        ).start()
        yield from self.action('Inventar importieren')
        yield from self.wait(
            lambda: getattr(self.settings_menu, 'import_control', None) is not None,
            'Progress not opened',
            30,
        )
        assert 'error' not in state, state

    def measured_selector(self, widget, name):
        sequence = self.debug.journal.seq
        self.scroll.scroll_to(widget, padding=30, animate=False)
        yield 0.3
        self.click(widget)
        yield from self.wait(
            lambda: self.active_selector is not None, 'Selector shell missing'
        )
        yield from self.wait(lambda: bool(self.selector_rows), 'Selector rows missing')
        yield 0.1
        events = [r for r in self.debug.journal.events() if r['seq'] > sequence]
        timings = [
            r['duration_ms']
            for r in events
            if r.get('operation') == 'touch_to_action_frame'
        ]
        assert timings, (name, events[-10:])
        self.latencies.append(
            {
                'selector': name,
                'touch_to_action_frame_ms': timings[-1],
                'goal_100ms': 'PASS' if timings[-1] <= 100 else 'OPEN',
            }
        )
        self.click(self.active_selector[3])
        yield from self.wait(lambda: self.active_selector is None, 'Selector close')

    def scenarios(self):
        self.file_dialog_runs = []
        self.latencies = []
        fixture = (
            Path(__file__).resolve().parents[1]
            / 'tests/fixtures/inventory_2c2b/INVENTAR_TEST_2000_SYNTHETISCH.json'
        )
        yield from self.inventory()
        store = self.inventory_menu.store
        previous = store.path.read_bytes() if store.path.exists() else None
        yield from self.native_import(fixture)
        control = self.settings_menu.import_control
        yield from self.wait(
            lambda: 0 < control.snapshot()['current'] < 2000,
            'No intermediate progress',
            30,
        )
        self.capture_view(out, 'visible_import_progress')
        # Wait for the actual OS down/up and the product's accepted cancel.
        # A completed preflight Future alone says nothing about cancellation;
        # its pending UI callback may still enqueue a durable commit.
        yield from self.action('Abbrechen')
        yield from self.wait(
            lambda: (
                control.snapshot()['cancelled']
                and all(f.done() for f in self.persistence.futures)
            ),
            'Native cancel not accepted or worker not finished',
            30,
        )
        yield 0.2
        assert not store.records
        assert (store.path.read_bytes() if store.path.exists() else None) == previous
        self.evidence.append(
            {
                'name': 'C3_IMPORT_CANCEL_NO_WRITES',
                'status': 'PASS',
                **control.snapshot(),
            }
        )
        yield from self.inventory()
        old_control = control
        yield from self.native_import(fixture)
        yield from self.wait(
            lambda: self.settings_menu.import_control is not old_control,
            'Second import did not start',
        )
        control = self.settings_menu.import_control
        yield from self.wait(
            lambda: len(store.records) == 2000 and self.active_selector is not None,
            'Mixed 2000 import missing',
            90,
        )
        yield from self.wait(
            lambda: bool(self.selector_rows), 'Import result rows missing'
        )
        state = control.snapshot()
        assert self.active_selector[3].text == 'Schließen'
        self.capture_view(out, 'visible_import_result')
        self.evidence.append(
            {
                'name': 'C3_MIXED_2000_IMPORT',
                'status': 'PASS',
                **state,
                'goal_5_seconds': 'PASS' if state['duration_ms'] <= 5000 else 'OPEN',
            }
        )
        yield from self.close_layers()
        # Establish an actual user-selected profile before probing its lists.
        yield from self.choose('Charakter', 'ADLER')
        yield from self.choose('Leistungstyp', 'DAMAGE')
        yield from self.choose('Skalierung', 'ANG')
        for name, widget in list(self.selector_widgets.items()):
            if not widget.disabled and self.selector_specs[name][0]:
                yield from self.measured_selector(widget, name)
        yield from self.inventory()
        for kind in ('Module', 'Kassetten', 'Arks'):
            yield from self.action(kind)
            sequence = self.debug.journal.seq
            yield from self.action('Aktive Stücke')
            yield from self.wait(
                lambda: bool(self.selector_rows), 'Inventory rows missing'
            )
            events = [r for r in self.debug.journal.events() if r['seq'] > sequence]
            timings = [
                r['duration_ms']
                for r in events
                if r.get('operation') == 'touch_to_action_frame'
            ]
            assert timings, kind
            self.latencies.append(
                {
                    'selector': kind,
                    'touch_to_action_frame_ms': timings[-1],
                    'goal_100ms': 'PASS' if timings[-1] <= 100 else 'OPEN',
                }
            )
            yield from self.close_layers()
            yield from self.inventory()
        (out / 'measurements.json').write_text(
            json.dumps(
                {
                    'checks': self.evidence,
                    'selector_latencies': self.latencies,
                    'scope': 'Actual CI Windows OS input; GL flip proxy, not physical display',
                },
                ensure_ascii=False,
                indent=2,
            )
            + '\n',
            encoding='utf-8',
            newline='\n',
        )


app = ImportProbe()
app.run()
assert app.result['status'] == 'PASS', app.result
