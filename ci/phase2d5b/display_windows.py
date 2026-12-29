"""Hosted CI only: all twelve shapes, S/A/B, synthetic bilingual names, actual labels."""

from pathlib import Path
from copy import deepcopy
from types import SimpleNamespace
import os, sys, json, uuid, subprocess

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
r = Path.cwd()
sys.path[:0] = [str(r / 'ci/phase2d4'), str(r / 'tools'), str(r)]
if len(sys.argv) == 1:
    for size in ('411x860', '320x640', '900x700'):
        for font in ('1', '1.1', '1.15', '1.3'):
            subprocess.run(
                [sys.executable, __file__, size, font], check=True, timeout=420
            )
    raise SystemExit(0)
source = r / 'ci/phase2d4/current_windows.py'
raw = (
    source.read_text(encoding='utf-8')
    .split('\napp = Probe()')[0]
    .replace("'build/d4_current_windows'", "'build/d5b_display_matrix'")
)
ns = {'__name__': '_d5_display', '__file__': str(source)}
exec(compile(raw, str(source), 'exec'), ns)
Base, out = ns['Base'], ns['out']
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.inventory_draft import new_record, fact, SOURCE, SOURCE_ID
from nte_gear_optimizer_app.inventory_canonical import seal
from nte_gear_optimizer_app.comparison_storage import data_stamp
from nte_gear_optimizer_app.console_plans import geometry
from nte_gear_optimizer_app.game_names import selected_language
from nte_gear_optimizer_app import texts as T

size, font = sys.argv[1:]


class Probe(Base):
    def on_start(self):
        import ctypes
        from ctypes import wintypes as W

        api = ctypes.windll.user32
        api.FindWindowW.restype = W.HWND
        api.FindWindowW.argtypes = [W.LPCWSTR, W.LPCWSTR]
        api.GetWindowThreadProcessId.argtypes = [W.HWND, ctypes.POINTER(W.DWORD)]
        api.GetForegroundWindow.restype = W.HWND
        api.GetClientRect.argtypes = [W.HWND, ctypes.POINTER(W.RECT)]
        api.ClientToScreen.argtypes = [W.HWND, ctypes.POINTER(W.POINT)]
        hwnd = api.FindWindowW(None, self.title)
        pid = W.DWORD()
        api.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        assert pid.value == os.getpid(), (
            'CI window lookup must target this process only'
        )
        before = {
            'window_pos': [ns['ns']['Window'].left, ns['ns']['Window'].top],
            'window_size': list(ns['ns']['Window'].size),
            'mouse': list(ns['ns']['Window'].mouse_pos),
        }
        # CI precondition only: all twelve tall viewports must actually fit the
        # disposable desktop. Do not rely on Windows' repeated-window cascade.
        ns['ns']['Window'].left = 48
        ns['ns']['Window'].top = 48
        origin = W.POINT()
        rect = W.RECT()
        api.ClientToScreen(hwnd, ctypes.byref(origin))
        api.GetClientRect(hwnd, ctypes.byref(rect))
        (out / 'OS_INPUT_PRECONDITION.json').write_text(
            json.dumps(
                {
                    'before': before,
                    'after_client_origin': [origin.x, origin.y],
                    'client_size': [rect.right, rect.bottom],
                    'screen_size': [api.GetSystemMetrics(0), api.GetSystemMetrics(1)],
                    'window_pid': pid.value,
                    'process_pid': os.getpid(),
                    'foreground_matches': api.GetForegroundWindow() == hwnd,
                    'scope': 'Same app viewport, only disposable CI desktop position normalized; no widget focus, synthetic draw, or input dispatch',
                },
                indent=2,
            )
            + '\n',
            encoding='utf-8',
            newline='\n',
        )
        super().on_start()

    def check_parts(self, row):
        assert row.parts
        for name, label in row.parts.items():
            if not label.text:
                continue
            assert round(label.x) >= round(row.x) and round(label.right) <= round(
                row.right
            ), ('CARD_X', name)
            assert round(label.y) >= round(row.y) and round(label.top) <= round(
                row.top
            ), ('CARD_Y', name, label.y, label.top, row.y, row.top)
            assert round(label.texture_size[0]) <= round(label.width), (
                'TEXT_WIDTH',
                name,
                label.text,
                label.size,
                label.texture_size,
            )
            assert round(label.texture_size[1]) <= round(label.height), (
                'TEXT_HEIGHT',
                name,
                label.text,
                label.size,
                label.texture_size,
            )

    def nudge(self, widget):
        ns['ns']['native_button'](
            SimpleNamespace(
                center_x=widget.center_x + 12,
                center_y=widget.center_y,
                to_window=widget.to_window,
            ),
            None,
        )

    def click(self, widget):
        import ctypes
        from ctypes import wintypes as W

        api = ctypes.windll.user32
        api.GetForegroundWindow.restype = W.HWND
        point = W.POINT()
        api.GetCursorPos(ctypes.byref(point))
        self.evidence.append(
            {
                'os_input_before_request': {
                    'cursor_screen': [point.x, point.y],
                    'sdl_cursor': list(ns['ns']['Window'].mouse_pos),
                    'window_focus': ns['ns']['Window'].focus,
                    'foreground_hwnd': int(api.GetForegroundWindow() or 0),
                    'window_pos': [ns['ns']['Window'].left, ns['ns']['Window'].top],
                }
            }
        )
        super().click(widget)

    def scenarios(self):
        yield 0.5
        catalog = deepcopy(self.vm.catalog)
        f = r / 'tests/fixtures/inventory_2c2/inventory_examples'
        module, cart, ark = [
            json.loads((f / n).read_bytes())['records'][0]
            for n in ('01_module.json', '02_cartridge.json', '03_ark.json')
        ]
        cart['set_id']['value'] = next(
            n['ObjectID']
            for n in catalog['Names']
            if n['DisplayName'] == 'Purpur: Zwillingsschmetterlinge'
            and n['Language'] == 'de'
        )
        ark['ark_id']['value'] = next(
            n['ObjectID']
            for n in catalog['Names']
            if n['DisplayName'] == 'Der Regen, der die Welt erschütterte'
            and n['Language'] == 'de'
        )
        names = []
        for kind, identifier, de, en in [
            ('CHARACTER', 'AKANE', 'Künstlicher Charakter', 'Synthetic Character'),
            ('ARK', ark['ark_id']['value'], 'Künstliche Ark ÄÖÜ – ß', 'Synthetic Ark'),
            (
                'SET',
                cart['set_id']['value'],
                'Künstliches langes Kassetten-Set mit mehreren getrennten Wörtern',
                'Synthetic long cartridge set name',
            ),
        ]:
            for language, name in [('de', de), ('en', en)]:
                names.append(
                    {
                        'ObjectKind': kind,
                        'ObjectID': identifier,
                        'Language': language,
                        'DisplayName': name,
                        'SourceID': 'SYNTHETIC_CI_ONLY',
                    }
                )
        # Use approved real names, not synthetic translations.
        assert len(catalog['Names']) == 132
        self.vm.catalog = catalog
        assert selected_language() == 'de'
        self.vm.choose_character('AKANE')
        self.vm.choose_ark(ark['ark_id']['value'])
        self.vm.step = 0
        self.render()
        yield 0.4
        from nte_gear_optimizer_app.game_names import name_pair

        expected = {
            T.UI['character']: name_pair(
                'CHARACTER', 'AKANE', 'Akane Rin', catalog=catalog
            ),
            T.UI['ark']: name_pair('ARK', ark['ark_id']['value'], catalog=catalog),
        }
        for label, pair in expected.items():
            widget = self.selector_widgets[label]
            assert pair['primary'] in widget.text, (label, pair, widget.text)
            if pair['secondary']:
                assert widget.markup and pair['secondary'] in widget.text, (
                    label,
                    pair,
                    widget.text,
                )
            assert (
                widget.texture_size[1] <= widget.height
                and widget.texture_size[0] <= widget.width
            )
        for button in (self.back_button, self.next_button):
            assert (
                button.texture_size[0] <= button.width + 1
                and button.texture_size[1] <= button.height + 1
            )
            assert button.y >= 0 and button.top <= self.root.height
        self.root.export_to_png(str(out / 'bilingual_main.png'))
        rows = []

        def add(row):
            row['sources'].setdefault(SOURCE_ID, deepcopy(SOURCE))
            row['id'] = str(uuid.UUID(int=len(rows) + 1, version=4))
            row['data_stamp'] = data_stamp(catalog)
            row.update(seal(row))
            rows.append(row)
            return row

        for shape_id, shape in geometry()['shapes'].items():
            for rarity in ('S', 'A', 'B'):
                row = deepcopy(module)
                row['native_shape_id'] = fact(shape_id)
                row['module_type'] = fact(shape['module_type'])
                row['rarity'] = fact(rarity)
                add(row)
        twin = add(deepcopy(rows[0]))
        incomplete = add(new_record('MODULE', catalog))
        for rarity in ('S', 'A', 'B'):
            for template in (cart, ark):
                row = deepcopy(template)
                row['rarity'] = fact(rarity)
                add(row)
        equipped = new_record('ASSIGNMENT', catalog)
        equipped['item_id'] = rows[0]['id']
        equipped['character_id'] = fact('AKANE')
        add(equipped)
        planned = new_record('ASSIGNMENT', catalog)
        planned['relationship'] = 'PLANNED'
        planned['item_id'] = rows[1]['id']
        planned['character_id'] = fact('AKANE')
        planned['build_id'] = fact('BUILD_AKANE_DEFAULT')
        add(planned)
        store = InventoryStore(out / 'gallery', catalog, 'SYNTHETIC_CI_ONLY')
        store.commit(records=rows)
        self.inventory_menu.store = store
        seen = set()
        representations = []
        for kind in ('MODULE', 'CARTRIDGE', 'ARK'):
            self.inventory_menu.module_filter = None
            self.inventory_menu.show_list(kind)
            yield 0.4
            scroll = self.active_selector[2]
            expected = {row['id'] for row in rows if row['record_type'] == kind}
            for index in range(len(expected)):
                extent = max(0, len(expected) * scroll.stride - scroll.height)
                scroll.scroll_y = (
                    max(0, 1 - index * scroll.stride / extent) if extent else 1
                )
                yield 0.045
                for identifier, _, widget in self.selector_rows:
                    self.check_parts(widget)
                    seen.add(identifier)
                    from nte_gear_optimizer_app.inventory_cards import card_parts

                    assert {
                        key: label.text for key, label in widget.parts.items()
                    } == card_parts(widget._card)
                    assert list(widget.glyph.cells) == widget._card['shape']
                    if widget._card['secondary']:
                        assert (
                            widget.parts['title'].font_size
                            > widget.parts['secondary'].font_size
                        )
                    if widget._card['carrier']:
                        assert (
                            widget.parts['carrier'].color[1]
                            > widget.parts['carrier'].color[0]
                        )
                    assert identifier not in widget.parts['title'].text
            assert expected <= seen, ('UNSEEN', kind, expected - seen)
            self.active_selector[1].export_to_png(
                str(out / ('inventory_' + kind + '.png'))
            )
            representations.append(
                {'kind': kind, 'rows': len(expected), 'all_seen': True}
            )
            self.nudge(self.active_selector[3])
            yield 0.05
            self.click(self.active_selector[3])
            yield from self.wait_click(
                lambda: self.active_selector is None, 'close gallery'
            )
        selected = []
        for identifier in (rows[0]['id'], twin['id']):
            self.inventory_menu.show_list('MODULE', callback=selected.append)
            yield 0.4
            scroll = self.active_selector[2]
            position = next(
                i for i, (_, value) in enumerate(scroll.entries) if value == identifier
            )
            scroll.scroll_y = max(
                0,
                1
                - position
                * scroll.stride
                / max(1, len(scroll.entries) * scroll.stride - scroll.height),
            )
            yield 0.15
            widget = next(
                w for value, _, w in self.selector_rows if value == identifier
            )
            self.nudge(widget)
            yield 0.05
            self.click(widget)
            yield from self.wait_click(
                lambda: bool(selected and selected[-1] == identifier),
                'distinct piece chosen',
            )
        assert selected == [rows[0]['id'], twin['id']]
        filter_measurements = []
        for value, label in [
            ('II', 'Typ II'),
            ('III', 'Typ III'),
            ('IV', 'Typ IV'),
            (None, 'Alle'),
        ]:
            if self.active_selector is None:
                self.inventory_menu.show_list('MODULE')
                yield 0.4
            button = next(
                w
                for w in self.active_selector[1].walk()
                if getattr(w, 'text', None) == label and hasattr(w, '_nte_callback')
            )
            original = button._nte_callback
            mark = []
            visible = []

            def timed(original=original):
                mark.append(__import__('time').perf_counter())
                return original()

            button._nte_callback = timed

            def shown(*_):
                if (
                    mark
                    and self.active_selector
                    and self.selector_rows
                    and self.inventory_menu.module_filter == value
                ):
                    cards = [w._card for _, _, w in self.selector_rows]
                    if value is None or all(c['module_type'] == value for c in cards):
                        visible.append(
                            (__import__('time').perf_counter() - mark[0]) * 1000
                        )
                        ns['ns']['Window'].unbind(on_flip=shown)

            ns['ns']['Window'].bind(on_flip=shown)
            self.nudge(button)
            yield 0.05
            self.click(button)
            yield from self.wait_click(
                lambda: bool(visible), 'typed filter actual rows visible'
            )
            self.nudge(self.active_selector[3])
            yield 0.05
            self.click(self.active_selector[3])
            yield from self.wait_click(
                lambda: self.active_selector is None, 'close before filter reopen'
            )
            self.inventory_menu.show_list('MODULE')
            yield 0.3
            assert self.inventory_menu.module_filter == value
            assert value is None or all(
                w._card['module_type'] == value for _, _, w in self.selector_rows
            )
            filter_measurements.append(
                {
                    'filter': label,
                    'dispatch_to_rows_flip_ms': visible[0],
                    'scope': 'real OS click, existing callback timed at entry; no equivalent type filter existed in 2D4',
                }
            )
        self.nudge(self.active_selector[3])
        yield 0.05
        self.click(self.active_selector[3])
        yield from self.wait_click(
            lambda: self.active_selector is None, 'close filtered gallery'
        )
        (out / 'FILTER_TIMINGS.json').write_text(
            json.dumps(filter_measurements, indent=2) + '\n',
            encoding='utf-8',
            newline='\n',
        )
        if size == '411x860' and font == '1.1':
            self.inventory_menu.module_filter = None
            self.inventory_menu.slot_menu('x')
            yield 0.3
            button = self.active_debug[1]['Modul wählen']
            self.nudge(button)
            yield 0.05
            self.click(button)
            yield from self.wait_click(
                lambda: self.active_selector is not None,
                'actual take-from-inventory list',
            )
            self.active_selector[1].export_to_png(str(out / 'take_from_inventory.png'))
            assert self.active_selector[2].cards
            widget = self.selector_rows[0][2]
            self.nudge(widget)
            yield 0.05
            self.click(widget)
            yield from self.wait_click(
                lambda: (
                    self.active_debug is not None
                    and 'Teilwerte übernehmen' in self.active_debug[1]
                ),
                'actual item preview through inventory adapter',
            )
            self.active_debug[0].export_to_png(
                str(out / 'take_from_inventory_preview.png')
            )
            button = self.active_debug[1]['Abbrechen']
            self.nudge(button)
            yield 0.05
            self.click(button)
            yield from self.wait_click(
                lambda: (
                    self.active_debug is not None
                    and 'Modul wählen' in self.active_debug[1]
                ),
                'cancel preview keeps slot values',
            )
            button = self.active_debug[1]['Abbrechen']
            self.nudge(button)
            yield 0.05
            self.click(button)
            yield 0.2
        self.inventory_menu.console.enter()
        yield 0.6
        console = self.inventory_menu.console
        assert console.popup and console.selector.cards
        for _, _, widget in console.selector.rendered_rows():
            self.check_parts(widget)
        assert console.config_button.texture_size[1] <= console.config_button.height
        console.popup.export_to_png(str(out / 'console_cards.png'))
        self.evidence.append(
            {
                'case': 'ALL_FORMS_SAB_NAMES_AND_DUPLICATES',
                'size': size,
                'font': font,
                'shapes': 12,
                'rarities': ['S', 'A', 'B'],
                'representations': representations,
                'different_selected_ids': len(set(selected)),
                'status': 'PASS',
            }
        )


app = Probe()
app.run()
assert app.result['status'] == 'PASS', app.result
