"""CI-only real OS imports, cancellation and selector first-frame observation."""

import json, os, sys, time, threading
from pathlib import Path

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
sys.argv = [__file__, 'prepare']
source = Path(__file__).with_name('c2_inventory_windows.py')
prefix = source.read_text(encoding='utf-8').split('\napp = InventoryProbe()')[0]
prefix = prefix.replace('build/c2_inventory_windows', 'build/c3_import_windows')
prefix = prefix.replace('Phase 2C-2b (CI source test)', 'Phase 2C-3b (CI source test)')
ns = {'__file__': str(source), '__name__': '_c3_native_helpers'}
exec(compile(prefix, str(source), 'exec'), ns)
Parent, base, out, native_dialog = [
    ns[k] for k in ('InventoryProbe', 'base', 'out', 'native_file_dialog')
]


class ImportProbe(Parent):
    def capture_import_progress(self, control):
        # A canvas/FBO export on the UI thread pauses event delivery while the
        # import worker keeps running. It can finish before the intended tap.
        # Read the real isolated CI window off-thread; no Kivy canvas access.
        import ctypes
        from ctypes import wintypes
        from PIL import ImageGrab

        find = ctypes.windll.user32.FindWindowW
        find.restype = wintypes.HWND
        find.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        handle = find(None, self.title)
        assert handle, 'CI application window not found'
        capture = {'requested_progress': control.snapshot()}

        def capture_window():
            started = time.monotonic()
            try:
                capture['started_progress'] = control.snapshot()
                ImageGrab.grab(window=handle).save(out / 'visible_import_progress.png')
            except Exception as error:
                capture['error'] = repr(error)
            finally:
                capture['duration_ms'] = (time.monotonic() - started) * 1000
                capture['done'] = True

        threading.Thread(target=capture_window, daemon=True).start()
        return capture

    def observe_dialog_selector(self, action, label):
        sequence = self.debug.journal.seq
        yield from self.action(action)
        yield from self.wait(
            lambda: bool(self.selector_rows), 'Selector options missing: ' + label
        )
        yield 0.05
        events = [row for row in self.debug.journal.events() if row['seq'] > sequence]
        frames = [
            row['duration_ms']
            for row in events
            if row.get('operation') == 'selector_total_first_frame'
        ]
        touches = [
            row['duration_ms']
            for row in events
            if row.get('operation') == 'touch_to_action_frame'
        ]
        assert frames and touches, (label, events[-10:])
        self.latencies.append(
            {
                'selector': label,
                'selector_first_frame_ms': frames[-1],
                'touch_to_action_frame_ms': touches[-1],
                'goal_100ms': 'PASS' if max(frames[-1], touches[-1]) <= 100 else 'OPEN',
            }
        )

    def inventory_form_selectors(self):
        from nte_gear_optimizer_app.inventory_fields import fields

        for kind in ('Module', 'Kassetten', 'Arks'):
            yield from self.action(kind)
            yield from self.action('Neues Stück')
            specs = fields(self.inventory_menu.draft.record, self.vm.catalog)
            for spec in specs:
                if spec['kind'] != 'choice':
                    continue
                if spec['path'] == 'native_shape_id':
                    # The friendly shape gallery is an action popup, not the
                    # generic descriptor selector. Keep real OS input and its
                    # first rendered action response, without fabricating a
                    # selector_total timing for a different UI component.
                    sequence = self.debug.journal.seq
                    yield from self.action('Form:')
                    yield from self.wait(
                        lambda: (
                            self.active_debug is not None
                            and 'Form unbekannt' in self.active_debug[1]
                        ),
                        'Friendly shape gallery missing',
                    )
                    labels = list(self.active_debug[1])
                    assert len(labels) == 14 and 'Zurück' in labels, labels
                    assert all('SHAPE_' not in label for label in labels), labels
                    yield 0.05
                    frames = [
                        row['duration_ms']
                        for row in self.debug.journal.events()
                        if row['seq'] > sequence
                        and row.get('operation') == 'touch_to_action_frame'
                    ]
                    assert frames, 'Shape gallery has no actual first-frame event'
                    self.latencies.append(
                        {
                            'selector': kind + ' / ' + spec['path'],
                            'component': 'friendly_shape_action_gallery',
                            'touch_to_action_frame_ms': frames[-1],
                            'goal_100ms': 'PASS' if frames[-1] <= 100 else 'OPEN',
                        }
                    )
                    yield from self.action('Form unbekannt')
                    assert (
                        self.inventory_menu.draft.record['native_shape_id']['state']
                        == 'UNKNOWN'
                    )
                else:
                    yield from self.observe_dialog_selector(
                        spec['label'] + ':', kind + ' / ' + spec['path']
                    )
                    # Actual unknown row; no invented/saved draft values.
                    yield from self.select_id(None)
            yield from self.action('Abbrechen')
            yield from self.close_layers()
            yield from self.inventory()
        assert len(self.inventory_menu.store.records) == 2000

    def assignment_selectors(self):
        # A named comparison is only test setup, made through the existing UI.
        yield from self.close_layers()
        self.click(self.settings_button)
        yield 0.3
        yield from self.action('Vergleich speichern unter')
        field = self.settings_menu.name_input
        self.click(field)
        yield from self.wait(lambda: field.focus, 'Comparison name focus')
        ns['unicode_keys']('CI Selektor 2C3')
        yield from self.action('Speichern')
        yield from self.wait(
            lambda: bool(self.persistence.store.records),
            'Named test comparison missing',
        )
        yield from self.close_layers()
        yield from self.inventory()
        yield from self.action('Module')
        yield from self.action('Aktive Stücke')
        yield from self.wait(
            lambda: bool(self.selector_rows), 'Module fixture list missing'
        )
        item = next(
            row
            for row in self.inventory_menu.store.records
            if row['record_type'] == 'MODULE'
        )
        yield from self.select_id(item['id'])
        yield from self.action('Zuordnungen')
        yield from self.observe_dialog_selector(
            'Geplant in', 'Zuordnung / Charakter (geplant)'
        )
        old_popup = self.active_selector[1]
        row = next(
            widget for value, _, widget in self.selector_rows if value == 'ADLER'
        )
        self.click(row)
        yield from self.wait_click(
            lambda: (
                self.active_selector is not None
                and self.active_selector[1] is not old_popup
            ),
            'Character selection opens planned comparison selector',
        )
        yield from self.wait(
            lambda: bool(self.selector_rows), 'Planned comparison list missing'
        )
        yield 0.1
        event = next(
            row
            for row in reversed(self.debug.journal.events())
            if row.get('operation') == 'selector_total_first_frame'
            and row.get('selector') == 'Gespeicherten Vergleich wählen'
        )
        self.latencies.append(
            {
                'selector': 'Zuordnung / gespeicherter Vergleich',
                'selector_first_frame_ms': event['duration_ms'],
                'goal_100ms': 'PASS' if event['duration_ms'] <= 100 else 'OPEN',
                'touch_scope': 'Opened by actual character-row selection; raw touch events retained',
            }
        )
        self.click(self.active_selector[3])
        yield from self.wait_click(
            lambda: self.active_selector is None, 'Cancel planned assignment'
        )
        yield from self.inventory()
        yield from self.action('Module')
        yield from self.action('Aktive Stücke')
        yield from self.wait(lambda: bool(self.selector_rows), 'Module list missing')
        yield from self.select_id(item['id'])
        yield from self.action('Zuordnungen')
        yield from self.observe_dialog_selector(
            'Ausgerüstet bei', 'Zuordnung / Charakter (ausgerüstet)'
        )
        yield from self.select_id('ADLER')
        yield from self.wait(
            lambda: any(
                row['record_type'] == 'ASSIGNMENT'
                for row in self.inventory_menu.store.records
            ),
            'Equipped test assignment missing',
        )
        yield from self.close_layers()
        yield from self.inventory()
        yield from self.action('Module')
        yield from self.action('Aktive Stücke')
        yield from self.wait(
            lambda: bool(self.selector_rows), 'Assigned module list missing'
        )
        yield from self.select_id(item['id'])
        yield from self.action('Zuordnungen')
        yield from self.action('Ausgerüstet bei Adler')
        yield from self.observe_dialog_selector(
            'Erwachen-Stufe:', 'Zuordnung / Erwachen'
        )
        yield from self.select_id(None)
        yield from self.close_layers()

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
        capture = self.capture_import_progress(control)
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
        yield from self.wait(
            lambda: capture.get('done', False), 'Progress capture unfinished'
        )
        assert 'error' not in capture, capture
        self.evidence.append({'progress_capture': capture})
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
        assert state['record_validations'] == 2000, state
        history = state['progress_history']
        assert [h['progress_percent'] for h in history] == sorted(
            h['progress_percent'] for h in history
        ), history
        assert [h['current'] for h in history] == sorted(
            h['current'] for h in history
        ), history
        assert self.active_selector[3].text == 'Schließen'
        self.capture_view(out, 'visible_import_result')
        frame = next(
            row
            for row in reversed(self.debug.journal.events())
            if row.get('operation') == 'selector_total_first_frame'
            and row.get('selector') == 'Inventar-Import – Ergebnis je Stück'
        )
        self.latencies.append(
            {
                'selector': 'Inventar-Import – Ergebnis je Stück',
                'selector_first_frame_ms': frame['duration_ms'],
                'touch_scope': 'Worker completion, no touch at this opening',
                'goal_100ms': 'PASS' if frame['duration_ms'] <= 100 else 'OPEN',
            }
        )
        self.evidence.append(
            {
                'name': 'C3_MIXED_2000_IMPORT',
                'status': 'PASS',
                **state,
                'goal_5_seconds': 'PASS' if state['duration_ms'] <= 5000 else 'OPEN',
            }
        )
        yield from self.close_layers()
        # The Samsung report's slow case was an unchanged repeated import.
        # Prove both its visible result and that every private inventory byte
        # (including pointer/.bak/generation files) stays unchanged.
        import hashlib

        def private_hashes():
            return {
                p.relative_to(store.directory).as_posix(): hashlib.sha256(
                    p.read_bytes()
                ).hexdigest()
                for p in store.directory.rglob('*')
                if p.is_file()
            }

        before_hashes = private_hashes()
        previous_control = control
        yield from self.inventory()
        yield from self.native_import(fixture)
        yield from self.wait(
            lambda: self.settings_menu.import_control is not previous_control,
            'Repeated import did not start',
        )
        control = self.settings_menu.import_control
        yield from self.wait(
            lambda: self.active_selector is not None and bool(self.selector_rows),
            'Unchanged import result missing',
            90,
        )
        unchanged = control.snapshot()
        assert (
            unchanged['record_validations'] == 2000 and not unchanged['committing']
        ), unchanged
        assert (
            unchanged['stage'] == 'Unverändert' and unchanged['progress_percent'] == 100
        )
        after_hashes = private_hashes()
        assert before_hashes == after_hashes and len(store.records) == 2000
        self.evidence.append(
            {
                'name': 'C3_REPEAT_2000_NO_WRITES',
                'status': 'PASS',
                'before_inventory_hashes': before_hashes,
                'after_inventory_hashes': after_hashes,
                **unchanged,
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
        yield from self.inventory_form_selectors()
        yield from self.assignment_selectors()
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
