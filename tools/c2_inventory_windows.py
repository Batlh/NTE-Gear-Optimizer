"""CI-only Windows OS input and native inventory dialogs across three processes."""

import ctypes, json, os, subprocess, sys, threading, time
from pathlib import Path

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
# Match the shipped TEST bundle's real metadata boundary, as a10 CI does.
# No runtime flags are forced; GPU diagnostics remain unavailable outside a
# metadata-marked test build. This file exists only in the isolated CI checkout.
metadata_path = Path(__file__).resolve().parents[1] / 'BUILD_METADATA.json'
if not metadata_path.exists():
    metadata_path.write_text(
        json.dumps(
            {
                'test_build': True,
                'commit': os.environ['GITHUB_SHA'],
                'emulator_test_only': False,
                'app_version': '0.29.0 Phase 2C-2b (CI source test)',
            }
        )
        + '\n',
        encoding='utf-8',
        newline='\n',
    )
else:
    assert (
        json.loads(metadata_path.read_text(encoding='utf-8')).get('test_build') is True
    )

if len(sys.argv) == 1:
    codes = []
    for args in [('prepare',), ('reopen',), ('reopen', 'bulk')]:
        codes.append(
            subprocess.run(
                [sys.executable, __file__, *args], check=False, timeout=420
            ).returncode
        )
        if codes[-1]:
            break
    assert codes == [0, 0, 0], codes
    raise SystemExit(0)
source = Path(__file__).with_name('c1_storage_windows.py')
prefix = source.read_text(encoding='utf-8').split('\napp = StorageProbe()')[0]
prefix = prefix.replace('build/c1_storage_windows', 'build/c2_inventory_windows')
prefix = prefix.replace(' + mode + ', " + ('bulk' if len(sys.argv)>2 else mode) + ")
ns = {'__file__': str(source), '__name__': '_c2_windows_existing_helpers'}
exec(compile(prefix, str(source), 'exec'), ns)
Parent, base, out, keys, unicode_keys, native_file_dialog = [
    ns[k]
    for k in (
        'StorageProbe',
        'base',
        'out',
        'keys',
        'unicode_keys',
        'native_file_dialog',
    )
]
phase = 'bulk' if len(sys.argv) > 2 else sys.argv[1]


class InventoryProbe(Parent):
    def close_layers(self):
        for _ in range(10):
            if self.active_selector:
                self.click(self.active_selector[3])
                yield 0.3
            elif self.active_debug:
                options = self.active_debug[1]
                key = next(
                    (
                        k
                        for label in ('Schließen', 'Abbrechen', 'Zurück')
                        for k in options
                        if k == label
                    ),
                    None,
                )
                assert key, options
                yield from self.action(key)
            else:
                # Durable mutation precedes its scheduled UI callback. Wait
                # for the ordered worker and a UI turn before declaring that
                # no layer remains; never click through a late result modal.
                yield from self.wait(
                    lambda: all(f.done() for f in self.persistence.futures),
                    'Ordered inventory work still active',
                    180,
                )
                yield 0.15
                if self.active_selector is not None or self.active_debug is not None:
                    continue
                return
        raise AssertionError('Layers did not close')

    def inventory(self):
        self.click(self.settings_button)
        yield 0.4
        yield from self.action('Inventar')
        yield from self.wait(
            lambda: (
                self.inventory_menu.store is not None and self.active_debug is not None
            ),
            'Inventory load',
            120,
        )

    def numeric(self, prefix, text):
        yield from self.action(prefix)
        field = self.inventory_menu.form_input
        assert field is not None
        self.click(field)
        yield from self.wait(lambda: field.focus, 'Inventory numeric focus')
        unicode_keys(text)
        yield from self.wait(lambda: field.text == text, 'Inventory OS input')
        yield from self.action('Übernehmen')

    def select_id(self, identifier):
        yield from self.wait(
            lambda: self.active_selector is not None, 'Selector not open'
        )
        yield 0.3
        row = next(w for value, name, w in self.selector_rows if value == identifier)
        self.click(row)
        yield from self.wait_click(lambda: self.active_selector is None, 'Selector row')

    def choose(self, label, identifier):
        # Step-one selectors below the fold need real scrolling before input.
        # Never click stale/offscreen geometry or repeat a missed click.
        widget = self.selector_widgets[label]
        self.scroll.scroll_to(widget, padding=30, animate=False)
        yield 0.4
        self.click(widget)
        yield 0.3
        yield from self.select_id(identifier)
        yield 0.3

    def dialog(self, title, path, action):
        state = {}
        self.file_dialog_runs.append(state)
        threading.Thread(
            target=native_file_dialog, args=(title, path, state), daemon=True
        ).start()
        yield from self.action(action)
        yield from self.wait(
            lambda: (
                state.get('done') or 'error' in state or path.exists()
                if title.endswith('exportieren')
                else self.settings_menu.document_busy
                or self.active_debug is not None
                or self.active_selector is not None
            ),
            'Native file dialog transition',
            30,
        )
        return state

    def import_file(self, path):
        state = {}
        self.file_dialog_runs.append(state)
        threading.Thread(
            target=native_file_dialog,
            args=('Inventar importieren', path, state),
            daemon=True,
        ).start()
        yield from self.inventory()
        yield from self.action('Inventar importieren')
        # Wait on the product outcome in the caller, not on a guessed dialog time.
        yield 0.4
        assert 'error' not in state, state

    def inventory_drag(self, scroll, direction):
        from ctypes import wintypes

        before = scroll.scroll_y
        native = ns['ns']['native_button']
        native(scroll, None)
        point = wintypes.POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(point))
        self.inventory_drag_done = False
        self.inventory_drag_error = None

        def gesture():
            try:
                ctypes.windll.user32.mouse_event(0x0002, 0, 0, 0, 0)
                started = time.perf_counter()
                for i in range(1, 97):
                    time.sleep(max(0, started + i / 120 - time.perf_counter()))
                    ctypes.windll.user32.SetCursorPos(
                        point.x, point.y + direction * round(i * 180 / 96)
                    )
            except Exception as error:
                self.inventory_drag_error = str(error)
            finally:
                ctypes.windll.user32.mouse_event(0x0004, 0, 0, 0, 0)
                self.inventory_drag_done = True

        threading.Thread(target=gesture, daemon=True).start()
        yield from self.wait(
            lambda: (
                self.inventory_drag_done
                and not self.active_touches
                and self.debug.scroll_observer.metrics.current is None
            ),
            'Native scroll settle',
            30,
        )
        assert self.inventory_drag_error is None, self.inventory_drag_error
        assert scroll.scroll_y != before

    def scenarios(self):
        self.file_dialog_runs = []
        if phase == 'prepare':
            yield from self.inventory()
            yield from self.action('Module')
            yield from self.action('Neues Stück')
            yield from self.numeric('Hauptwert ANG', '84')
            yield from self.numeric('Verstärkungsstufe', '0')
            yield from self.action('Stück speichern')
            yield from self.wait(
                lambda: len(self.inventory_menu.store.records) == 1, 'Piece not saved'
            )
            yield from self.wait(
                lambda: (
                    (
                        self.active_selector is not None
                        and self.active_selector[0] == 'Stück gespeichert – Hinweise'
                    )
                    or (
                        self.active_debug is not None
                        and 'Archivieren' in self.active_debug[1]
                    )
                ),
                'Saved piece form completion not shown',
            )
            record = self.inventory_menu.store.records[0]
            assert record['main_stats']['STAT_ATK']['value']['value'] == '84'
            (base / 'expected_piece.json').write_text(
                json.dumps(record, ensure_ascii=False), encoding='utf-8', newline='\n'
            )
            self.evidence.append(
                {
                    'name': 'WINDOWS_CREATE_PIECE_NATIVE_INPUT',
                    'status': 'PASS',
                    'id': record['id'],
                }
            )
            yield from self.close_layers()
            yield from self.inventory()
            yield from self.action('Inventar exportieren')
            yield from self.action('Alles exportieren')
            state = {}
            self.file_dialog_runs.append(state)
            path = base / 'NTE_Inventar_CI.json'
            threading.Thread(
                target=native_file_dialog,
                args=('Inventar exportieren', path, state),
                daemon=True,
            ).start()
            yield from self.action('Export bestätigen')
            yield from self.wait(
                lambda: path.exists() or 'error' in state, 'Export not saved', 30
            )
            assert 'error' not in state, state
            doc = json.loads(path.read_bytes())
            assert doc['content_type'] == 'NTE_INVENTORY'
            self.evidence.append(
                {
                    'name': 'WINDOWS_INVENTORY_NATIVE_EXPORT',
                    'status': 'PASS',
                    'dialog': state,
                }
            )
        elif phase == 'reopen':
            yield from self.inventory()
            original = json.loads((base / 'expected_piece.json').read_bytes())
            assert self.inventory_menu.store.records[0]['id'] == original['id']
            self.evidence.append(
                {
                    'name': 'WINDOWS_RESTART_PIECE_PRESENT',
                    'status': 'PASS',
                    'load_ms': self.inventory_menu.last_load_ms,
                }
            )
            yield from self.close_layers()
            doc = json.loads((base / 'NTE_Inventar_CI.json').read_bytes())
            doc['records'][0]['main_stats']['STAT_ATK']['value']['value'] = '85'
            path = base / 'NTE_C2_changed.json'
            path.write_text(
                json.dumps(doc, ensure_ascii=False), encoding='utf-8', newline='\n'
            )
            yield from self.import_file(path)
            yield from self.wait(
                lambda: (
                    self.active_debug is not None
                    and any('eigene Kopie' in k for k in self.active_debug[1])
                ),
                'Conflict not asked',
            )
            yield from self.action('Als eigene Kopie übernehmen')
            # The worker mutates records before its UI completion callback.
            # Observe the real summary, then close it, never race a late modal.
            yield from self.wait(
                lambda: (
                    self.active_selector is not None
                    and self.active_selector[0] == 'Inventar-Import – Ergebnis je Stück'
                ),
                'Import completion summary not shown',
                120,
            )
            yield from self.wait(
                lambda: len(self.inventory_menu.store.records) == 2,
                'Copy import not committed',
                120,
            )
            copied = next(
                r
                for r in self.inventory_menu.store.records
                if r['id'] != original['id']
            )
            assert (
                copied['modified']
                and copied['main_stats']['STAT_ATK']['value']['value'] == '85'
            )
            self.evidence.append(
                {'name': 'WINDOWS_NATIVE_IMPORT_CONFLICT_COPY', 'status': 'PASS'}
            )
            yield from self.close_layers()
            yield from self.inventory()
            yield from self.action('Module')
            yield from self.action('Aktive Stücke')
            yield from self.select_id(original['id'])
            yield from self.action('Archivieren')
            yield from self.wait(
                lambda: original['id'] in self.inventory_menu.store.archived,
                'Archive missing',
            )
            yield from self.wait(
                lambda: (
                    self.active_debug is not None
                    and 'Aktive Stücke' in self.active_debug[1]
                ),
                'Archive completion menu not shown',
            )
            self.evidence.append(
                {'name': 'WINDOWS_ARCHIVE_NO_DELETE', 'status': 'PASS'}
            )
            yield from self.close_layers()
            yield from self.choose('Charakter', 'ADLER')
            yield from self.choose('Leistungstyp', 'DAMAGE')
            yield from self.choose('Skalierung', 'ANG')
            self.click(self.next_button)
            yield 0.4
            field = self.inputs[('current', 'ScaleDirect')]
            self.scroll.scroll_to(field, padding=30)
            yield 0.4
            self.click(field)
            yield from self.wait(lambda: field.focus, 'Current total focus')
            unicode_keys('2560')
            yield from self.wait(
                lambda: self.vm.current.get('ScaleDirect') == '2560',
                'Current total input',
            )
            self.click(self.next_button)
            yield 0.4
            for slot in ('x', 'y'):
                totals = dict(self.vm.current)
                button = self.inventory_buttons[slot]
                self.scroll.scroll_to(button, padding=20)
                yield 0.3
                self.click(button)
                yield 0.4
                yield from self.action('Modul wählen')
                yield from self.select_id(copied['id'])
                yield from self.action('Teilwerte übernehmen')
                yield from self.wait(
                    lambda: (
                        self.persistence.store.current is not None
                        and slot
                        in self.persistence.store.current.get('inventory_refs', {})
                    ),
                    'Take not committed',
                )
                assert (
                    self.vm.current == totals
                    and getattr(self.vm, 'item_' + slot)['ScaleDirect'] == '85'
                )
                self.evidence.append(
                    {
                        'name': 'WINDOWS_TAKE_' + slot.upper() + '_TOTALS_UNCHANGED',
                        'status': 'PASS',
                    }
                )
            from copy import deepcopy
            from nte_gear_optimizer_app.comparison_storage import canonical, seal

            doc['records'] = []
            for i in range(2000):
                row = deepcopy(original)
                row['id'] = f'00000000-0000-4000-8000-{i:012d}'
                row['sources'] = {
                    k: {
                        **v,
                        'kind': 'SYNTHETIC',
                        'status': 'CI_PERFORMANCE_NOT_OWNED_DATA',
                    }
                    for k, v in row['sources'].items()
                }
                doc['records'].append(seal(row))
            path = base / 'NTE_C2_2000_SYNTHETIC.json'
            path.write_bytes(canonical(doc))
            yield from self.import_file(path)
            yield from self.wait(
                lambda: len(self.inventory_menu.store.records) == 2002,
                'Bulk not imported',
                180,
            )
            self.evidence.append(
                {'name': 'WINDOWS_2000_NATIVE_IMPORT', 'status': 'PASS'}
            )
        else:
            yield from self.inventory()
            assert len(self.inventory_menu.store.records) == 2002
            self.evidence.append(
                {
                    'name': 'WINDOWS_2000_RESTART_LOAD',
                    'status': 'PASS',
                    'load_ms': self.inventory_menu.last_load_ms,
                }
            )
            yield from self.action('Module')
            yield from self.action('Aktive Stücke')
            yield 0.5
            assert 0 < len(self.selector_rows) < 50
            yield from self.wait(
                lambda: (
                    self.inventory_menu.selector_warmup.last['status'] == 'PREPARED'
                ),
                'Inventory GL preparation missing',
                20,
            )
            assert self.inventory_menu.selector_warmup.last['outside_gesture']
            assert self.inventory_menu.selector_warmup.last['textures'] > 0
            from ctypes import wintypes

            scroll = self.active_selector[2]
            from c2b_raster_pixels import compare_rows

            pixel_rows = yield from compare_rows(self, scroll, out)
            raster_before = scroll.raster_stats()
            pool_before = dict(getattr(scroll, 'pool_stats', {}))
            for direction in (-1, 1, -1):
                yield from self.inventory_drag(scroll, direction)
            profile = self.debug.scroll_observer.summary()
            pool_after = dict(getattr(scroll, 'pool_stats', {}))
            assert scroll.raster_stats()['failures'] == 0
            assert (
                scroll.raster_stats()['allocations'] == raster_before['allocations']
            ), 'Render targets were not fully warmed before gesture'
            assert pool_after['constructed'] == pool_before['constructed'], (
                'Widget creation during inventory gesture'
            )
            assert pool_after['geometry_updates'] == pool_before['geometry_updates'], (
                'List relayout during inventory gesture'
            )
            (out / 'inventory_pool_measurement.json').write_text(
                json.dumps(
                    {
                        'raster_stats': scroll.raster_stats(),
                        'before': pool_before,
                        'after': pool_after,
                        'list_first_visible_ms': self.inventory_menu.last_list_visible_ms,
                        'scope': 'Actual native Windows OS drag; counters are production events, not configured expectations',
                    }
                ),
                encoding='utf-8',
                newline='\n',
            )
            (out / 'inventory_2000_performance.json').write_text(
                json.dumps(profile, ensure_ascii=False, indent=2),
                encoding='utf-8',
                newline='\n',
            )
            self.evidence.append(
                {
                    'name': 'WINDOWS_2000_VIRTUAL_OS_DRAG',
                    'status': 'PASS',
                    'rows': len(self.selector_rows),
                    'device_refresh_goal': 'UNVERIFIED_WINDOWS_CI_IS_NOT_SAMSUNG',
                }
            )
            self.capture_view(out, 'inventory_2000')
            # Additive causal diagnostics only, NEVER substituted for the
            # normal three-gesture product profile saved above.
            from kivy.core.window import Window

            diagnostic_before = {
                g['touch_id'] for g in self.debug.scroll_observer.summary()['gestures']
            }
            self.debug.variants.settings.request('gpu_finish', True)
            yield 0.6
            assert self.debug.variants.settings.flags['gpu_finish']
            try:
                yield from self.inventory_drag(scroll, 1)
                (out / 'inventory_DIAGNOSTIC_GPU_WAIT.json').write_text(
                    json.dumps(
                        {
                            'scope': 'DIAGNOSTIC_GPU_SYNC_PERTURBS_TIMING_NOT_GOAL_PROOF',
                            'gesture_records': [
                                g
                                for g in self.debug.scroll_observer.summary()[
                                    'gestures'
                                ]
                                if g['touch_id'] not in diagnostic_before
                            ],
                        },
                        ensure_ascii=False,
                    ),
                    encoding='utf-8',
                    newline='\n',
                )
            finally:
                self.debug.variants.settings.request('gpu_finish', False)
            yield 0.6
            # Keep all widgets, input state and formulas intact; suppress only
            # the underlying page canvas in this CI-only diagnostic gesture.
            # Modal list stays visible. Restore exact canvas position even on
            # failure; no such suppression exists in the shipped application.
            diagnostic_before = {
                g['touch_id'] for g in self.debug.scroll_observer.summary()['gestures']
            }
            canvas = Window.canvas
            background = self.root_box.canvas
            original_position = canvas.children.index(background)
            canvas.remove(background)
            try:
                yield from self.inventory_drag(scroll, -1)
                (out / 'inventory_DIAGNOSTIC_NO_PAGE_DRAW.json').write_text(
                    json.dumps(
                        {
                            'scope': 'DIAGNOSTIC_UNDERLYING_PAGE_CANVAS_REMOVED_NOT_GOAL_PROOF',
                            'gesture_records': [
                                g
                                for g in self.debug.scroll_observer.summary()[
                                    'gestures'
                                ]
                                if g['touch_id'] not in diagnostic_before
                            ],
                        },
                        ensure_ascii=False,
                    ),
                    encoding='utf-8',
                    newline='\n',
                )
            finally:
                canvas.insert(original_position, background)
            yield 0.6
            # Preserve the strict pixel failure; performance files above are
            # diagnostic evidence, never permission to promote a failed UI.
            assert all(v['max_channel_delta'] <= 2 for v in pixel_rows), pixel_rows
        yield 0.5


app = InventoryProbe()
app.run()
assert app.result['status'] == 'PASS', app.result
