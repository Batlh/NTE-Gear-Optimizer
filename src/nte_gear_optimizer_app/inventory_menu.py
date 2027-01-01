"""Inventory UI adapter. Store work uses the existing ordered background worker."""

from .game_names import display_name, selected_language

from .data_stamps import is_current_stamp

from copy import deepcopy
from time import perf_counter

from kivy.metrics import dp
from kivy.utils import platform

from .presentation_messages import human_message, outcome_label
from .inventory_store import InventoryStore
from .comparison_storage import data_stamp
from .inventory_draft import (
    RecordDraft,
    new_record,
    summary,
    pointer,
    fact,
    SOURCE,
    SOURCE_ID,
)
from .inventory_fields import fields, display_choice
from .inventory_canonical import integer_text, display_integer, display_number
from .inventory_codec import fact_value, InventoryError
from .design_widgets import DesignTextInput


class InventoryMenu:
    def __init__(self, app):
        self.app = app
        self.store = None
        from .inventory_cards import CardIndex

        self.card_index = CardIndex()
        self.loading = False
        self.last_load_ms = None
        self.last_list_visible_ms = None
        self.draft = None
        self.form_input = None
        self.selected_type = 'MODULE'
        self.module_filter = None
        self.show_archived = False
        self.selector_popup = None
        self.list_anchors = {}
        from .console_menu import ConsoleMenu

        self.console = ConsoleMenu(self)
        from .result_warmup import ResultTextureWarmup
        from kivy.clock import Clock

        def emit(event, **fields):
            if event == 'result_texture_warmup':
                event = 'inventory_texture_warmup'
            if fields.get('operation') == 'result_texture_warmup':
                fields['operation'] = 'inventory_texture_warmup'
            fields['step'] = self.app.vm.step + 1
            fields['scope'] = 'visible_inventory_selector_rows'
            self.p.emit(event, **fields)

        self.selector_warmup = ResultTextureWarmup(
            Clock,
            self.app.warmup_busy,
            lambda body: bool(
                self.app.active_selector and body.parent is self.app.active_selector[1]
            ),
            emit,
        )
        from .card_preparation import CardPreparation

        self.card_preparer = CardPreparation(
            Clock, self.app.warmup_busy, self.card_index, self.p.emit
        )

    @property
    def settings(self):
        return self.app.settings_menu

    @property
    def p(self):
        return self.app.persistence

    def ensure(self, callback):
        if self.store is not None:
            self.store.build_ids = {r['id'] for r in self.p.store.records}
            callback()
            return
        if self.loading:
            self.settings.notice(
                'Inventar wird geladen; der Vergleich bleibt bedienbar.'
            )
            return
        preparer = getattr(self, 'card_preparer', None)
        if preparer is not None:
            preparer.cancel('RELOADING')
        self.loading = True
        from kivy.clock import Clock

        def loading_notice(_):
            if self.loading:
                self.settings.notice('Inventar wird geprüft …')

        loading_tick = Clock.schedule_once(loading_notice, 1)
        directory = self.app.user_data_dir
        catalog = self.app.vm.catalog
        builds = {r['id'] for r in self.p.store.records}
        version = self.p.store.app_version

        language = selected_language()

        def load():
            started = perf_counter()
            try:
                from functools import partial
                from nte_gear_optimizer_app.inventory_load_gc import ValidatedLoadGC

                store = InventoryStore(directory, catalog, version, build_ids=builds)
                policy = getattr(getattr(self.app, 'debug', None), 'gc_policy', None)
                store.validated_page_context = partial(ValidatedLoadGC, policy=policy)
                store.load()
                return store, (perf_counter() - started) * 1000, None
            except Exception as error:
                return None, (perf_counter() - started) * 1000, str(error)

        def done(result):
            loading_tick.cancel()
            self.store, self.last_load_ms, error = result
            self.loading = False
            notice = getattr(self.app, 'persistence_notice', None)
            if notice is not None and notice.text == 'Inventar wird geprüft …':
                notice.text = ''
                self.settings.refresh_integrity_notice()
            if error is not None:
                self.settings.notice(
                    'Inventar konnte nicht geladen werden: '
                    + error
                    + '; Vergleich bleibt bedienbar.'
                )
                return
            self.p.emit(
                'performance',
                operation='inventory_load',
                duration_ms=round(self.last_load_ms, 3),
                records=len(self.store.records),
                over_100_ms=self.last_load_ms > 100,
            )
            if self.store.notices:
                self.settings.messages.extend(self.store.notices)
                self.settings.notice(
                    'Inventarhinweise vorhanden; Einzelheiten unter Einstellungen → Hinweise.'
                )
            # A user can open the inventory before deferred startup I/O.
            # Its own callback must still finish the existing reference notice.
            if callback != self.settings.refresh_integrity_notice:
                self.settings.refresh_integrity_notice()
            preparer = getattr(self, 'card_preparer', None)
            if preparer is not None:
                preparer.start(self.store.records, catalog, language)
            callback()

        self.p.submit(load, done)

    def suspend(self):
        self.card_preparer.cancel('BACKGROUND_OR_STOPPED')
        suspend = getattr(self.console, 'suspend', None)
        if suspend is not None:
            suspend()
        self.selector_warmup.cancel('BACKGROUND_OR_STOPPED')

    def resume(self):
        if self.store is not None:
            self.card_preparer.start(
                self.store.records, self.app.vm.catalog, selected_language()
            )
        popup = self.selector_popup() if self.selector_popup else None
        if (
            popup is not None
            and self.app.active_selector
            and self.app.active_selector[1] is popup
        ):
            self.selector_warmup.request(popup.children[0], 'inventory_selector_resume')

    def menu(self):
        started = perf_counter()
        observer = getattr(self.console, 'output_observer', None)
        if observer is None:
            # Output timing is optional, never a prerequisite for opening data.
            self.ensure(self._menu)
            return
        touch = (
            observer.last_touch
            if observer.last_touch is not None and started - observer.last_touch <= 3
            else None
        )

        def opened():
            self._menu()
            popup, buttons = self.app.active_debug
            observer.arm(
                'inventory_menu',
                lambda: (
                    self.app.active_debug is not None
                    and self.app.active_debug[0] is popup
                    and bool(popup.parent)
                    and all(
                        button.texture is not None
                        and button.texture.id > 0
                        and button.width > 0
                        and button.height > 0
                        for button in buttons.values()
                    )
                ),
                started=started,
                touch_started=touch,
                operation='inventory_menu_wait',
            )

        self.ensure(opened)

    def _menu(self):
        different = self.store.different_stamp_count()
        newer = self.store.newer_count()
        self.settings.popup(
            'Inventar'
            + (f' – {different} Stücke mit anderem Datenstand' if different else '')
            + (
                f' – {newer} Einträge benötigen eine neuere App-Version; bleiben erhalten'
                if newer
                else ''
            ),
            [
                *(
                    [
                        (
                            'Alle auf aktuellen Datenstand übernehmen',
                            self.confirm_adopt_all,
                        )
                    ]
                    if different
                    else []
                ),
                ('Konsole planen', self.console.enter),
                ('Module', lambda: self.type_menu('MODULE')),
                ('Kassetten', lambda: self.type_menu('CARTRIDGE')),
                ('Arks', lambda: self.type_menu('ARK')),
                ('Inventar exportieren', self.export_menu),
                ('Inventar importieren', self.import_dialog),
                ('Zurück', self.settings.menu),
            ],
        )

    def type_menu(self, kind):
        self.settings.refresh_integrity_notice()
        self.selected_type = kind
        label = {'MODULE': 'Module', 'CARTRIDGE': 'Kassetten', 'ARK': 'Arks'}[kind]
        self.settings.popup(
            label,
            [
                ('Aktive Stücke', lambda: self.show_list(kind, False)),
                ('Archivierte Stücke', lambda: self.show_list(kind, True)),
                ('Neues Stück', lambda: self.new(kind)),
                ('Zurück', self.menu),
            ],
        )

    def select(
        self,
        title,
        entries,
        callback,
        current=None,
        *,
        pooled=False,
        cards=None,
        filters=None,
        private=False,
        on_cancel=None,
        anchor=None,
    ):
        self.app.selector_specs[title] = (entries, current)
        self.app.open_selector(
            title,
            entries,
            callback,
            inventory_pool=pooled,
            inventory_cards=cards,
            inventory_filters=filters,
            inventory_anchor=anchor,
            private=private,
            on_cancel=on_cancel,
        )
        if self.app.active_selector is not None:
            popup = self.app.active_selector[1]
            selector = self.app.active_selector[2]
            selector.private_labels = private
            if private:
                for _, _, row in selector.rendered_rows():
                    row._nte_diagnostic_label = 'Konsole: Planauswahl'
            import weakref

            self.selector_popup = weakref.ref(popup)
            popup.bind(
                on_dismiss=lambda *_: self.selector_warmup.cancel('SELECTOR_CLOSED')
            )
            self.selector_warmup.request(popup.children[0], 'inventory_selector_entry')

    def show_list(self, kind, archived=False, callback=None):
        opened_at = perf_counter()
        self.selected_type, self.show_archived = kind, archived
        rows = [
            r
            for r in self.store.records
            if r['record_type'] == kind and (r['id'] in self.store.archived) == archived
        ]
        from .inventory_cards import card_text, equipped_index
        from collections import Counter

        carriers = equipped_index(
            self.store.all_records(), self.app.vm.catalog, self.store.archived
        )
        # Match the existing shape-first display rule before preparing cards.
        # A filtered list needs only its own cards; every other item remains
        # indexed and immediately reachable by the other filters.
        from .inventory_cards import display_module_type

        if kind == 'MODULE' and self.module_filter:
            rows = [r for r in rows if display_module_type(r) == self.module_filter]
        prepared_start = perf_counter()
        cards = {
            r['id']: self.card_index.get(r, self.app.vm.catalog, carriers) for r in rows
        }
        self.app.debug.performance.record(
            'inventory_cards_on_demand', prepared_start, records=len(rows)
        )
        fingerprints = Counter(card_text(v) for v in cards.values())
        occurrences = Counter()
        entries = []
        for r in rows:
            data = cards[r['id']]
            text = card_text(data)
            if fingerprints[text] > 1:
                occurrences[text] += 1
                data['title'] += ' · Nr. ' + str(occurrences[text])
                text = card_text(data)
            marker = (
                '⚠ '
                if r['modified']
                or any(
                    w.get('code') not in {'INV-T03', 'INV-V06'}
                    for w in self.store.diagnostics.get(r['id'], [])
                )
                else ''
            )
            if marker:
                data['title'] = marker + data['title']
            entries.append((marker + text, r['id']))
        title = (
            ('Archivierte ' if archived else '')
            + {'MODULE': 'Module', 'CARTRIDGE': 'Kassetten', 'ARK': 'Arks'}[kind]
            + f' ({len(entries)})'
        )
        filters = None
        if kind == 'MODULE':

            def choose_filter(value):
                self.list_anchors.clear()
                self.module_filter = value
                self.show_list(kind, archived, callback)

            filters = [
                (
                    label,
                    lambda value=value: choose_filter(value),
                    self.module_filter == value,
                )
                for label, value in [
                    ('Alle', None),
                    ('Typ II', 'II'),
                    ('Typ III', 'III'),
                    ('Typ IV', 'IV'),
                ]
            ]
        anchor_key = (kind, archived, self.module_filter if kind == 'MODULE' else None)

        self.select(
            title,
            entries,
            callback or self.record_menu,
            pooled=True,
            cards=cards,
            filters=filters,
            private=True,
            anchor=self.list_anchors.get(anchor_key),
        )
        from kivy.core.window import Window

        popup = self.app.active_selector[1]

        def remember_anchor(*_):
            active = self.app.active_selector
            if active is not None and active[1] is popup:
                selector = active[2]
                if hasattr(selector, 'viewport_anchor'):
                    self.list_anchors[anchor_key] = selector.viewport_anchor()

        popup.bind(on_dismiss=remember_anchor)

        def shown(*_):
            if (
                self.app.active_selector is None
                or self.app.active_selector[1] is not popup
            ):
                Window.unbind(on_flip=shown)
            elif self.app.selector_rows:
                self.last_list_visible_ms = (perf_counter() - opened_at) * 1000
                Window.unbind(on_flip=shown)

        Window.bind(on_flip=shown)

    def record_menu(self, identifier):
        r = next(r for r in self.store.records if r['id'] == identifier)
        actions = [
            ('Bearbeiten', lambda: self.edit(r)),
            ('Zuordnungen', lambda: self.assignments(r)),
            *(
                [('Auf aktuellen Datenstand übernehmen', lambda: self.confirm_adopt(r))]
                if not is_current_stamp(self.app.vm.catalog, r['data_stamp'])
                else []
            ),
        ]
        if identifier in self.store.archived:
            actions.append(
                (
                    'Wiederherstellen',
                    lambda: self.p.submit(
                        lambda: self.store.restore(identifier),
                        lambda _: self.type_menu(r['record_type']),
                    ),
                )
            )
        else:
            actions.append(
                (
                    'Archivieren',
                    lambda: self.p.submit(
                        lambda: self.store.archive(identifier),
                        lambda _: self.type_menu(r['record_type']),
                    ),
                )
            )
        warnings = list(self.store.diagnostics.get(identifier, []))
        for assignment in self.store.all_records():
            if assignment.get('item_id') == identifier:
                warnings.extend(self.store.diagnostics.get(assignment['id'], []))
        if warnings:
            actions.append(
                (
                    'Hinweise zum Stück',
                    lambda: self.settings.show_messages(
                        'Stückhinweise', [human_message(w['message']) for w in warnings]
                    ),
                )
            )
        actions.append(('Endgültig löschen …', lambda: self.confirm_delete(r)))
        actions.append(('Zurück', lambda: self.type_menu(r['record_type'])))
        self.settings.popup(summary(r, self.app.vm.catalog), actions)

    def new(self, kind):
        self.edit(new_record(kind, self.app.vm.catalog))

    def edit(self, record):
        self.draft = RecordDraft(record, self.app.vm.catalog)
        self.form()

    def form(self):
        actions = []
        record = self.draft.record
        if record['record_type'] == 'MODULE':
            from .console_plans import geometry

            native = fact_value(record['native_shape_id'])
            shape = geometry()['shapes'].get(native)
            if shape and fact_value(record['module_type']) not in (
                None,
                shape['module_type'],
            ):
                actions.append(
                    (
                        'Hinweis: Typ und Form widersprechen sich; Speichern bleibt möglich.',
                        self.form,
                    )
                )
        for spec in fields(self.draft.record, self.app.vm.catalog):
            if spec['path'] == 'native_shape_id':
                spec = {**spec, 'label': 'Form'}
            parent, key = pointer(self.draft.record, spec['path'])
            value = fact_value(parent[key])
            shown = (
                display_number(value)
                if spec['path'].endswith('.value')
                else display_integer(value)
                if type(value) is int
                else str(value)
            )
            if spec['path'] == 'native_shape_id' and value is not None:
                from .console_plans import geometry

                shown = (
                    geometry()['shapes'].get(value, {}).get('name', 'Form unbekannt')
                )
            text = (
                {
                    'UNKNOWN': 'unbekannt',
                    'EMPTY': 'bewusst leer',
                    'NOT_APPLICABLE': 'nicht anwendbar',
                }.get(parent[key].get('state'), 'unbekannt')
                if value is None
                else display_choice(spec['path'], shown, self.app.vm.catalog)
            )
            error = self.draft.errors.get(spec['path'])
            label = spec['label'] + ': ' + text + ('\n⚠ ' + error if error else '')
            actions.append((label, lambda spec=spec: self.edit_field(spec)))
        actions += [
            ('Stück speichern', self.save_draft),
            ('Abbrechen', lambda: self.type_menu(self.draft.record['record_type'])),
        ]
        self.settings.popup('Stück erfassen / bearbeiten', actions)

    def edit_field(self, spec):
        path = spec['path']
        if path == 'native_shape_id':
            self.console.shape_choice(spec)
            return
        if spec['kind'] == 'choice':
            entries = [('unbekannt', None)] + sorted(
                [
                    (display_choice(path, v, self.app.vm.catalog), v)
                    for v in spec['choices']
                ],
                key=lambda row: row[0].casefold(),
            )

            if path == 'set_id':
                entries[1:1] = [
                    ('Bewusst ohne Set-Angabe', '@EMPTY'),
                    ('Nicht anwendbar (Nutzerangabe)', '@NOT_APPLICABLE'),
                ]

            def choose(value):
                if value in ('@EMPTY', '@NOT_APPLICABLE'):
                    self.draft.set_unknown(path, state=value[1:])
                elif value is None:
                    self.draft.set_unknown(path)
                else:
                    self.draft.set_value(path, value)
                self.form()

            self.select(spec['label'], entries, choose)
            return
        parent, key = pointer(self.draft.record, path)
        initial = self.draft.raw_inputs.get(path, fact_value(parent[key]))

        def accept():
            self.form_input.focus = False
            if self.draft.set_value(
                path,
                self.form_input.text,
                integer=spec['kind'] == 'integer',
                numeric=True,
            ):
                self.form()
            else:
                self.edit_field(spec)

        def unknown():
            self.draft.set_unknown(path)
            self.form()

        popup = self.settings.popup(
            spec['label'],
            [('Übernehmen', accept), ('unbekannt', unknown), ('Zurück', self.form)],
        )
        widget = DesignTextInput(
            text=''
            if initial is None
            else integer_text(initial)
            if type(initial) is int
            else str(initial),
            multiline=False,
            font_name='NTEText',
            size_hint_y=None,
            height=dp(52),
            input_type='number' if platform == 'android' else 'text',
            keyboard_mode='managed' if platform == 'android' else 'auto',
            unfocus_on_touch=False,
            write_tab=False,
        )
        widget._nte_integer_only = spec['kind'] == 'integer'
        self.form_input = widget
        if self.app.numeric_mirror is not None:
            self.app.numeric_mirror.attach(widget)
        if self.app.keyboard_session is not None:
            widget.bind(focus=self.app.keyboard_session.focus_changed)
        layout = popup.children[0]
        if path in self.draft.errors:
            layout.add_widget(
                self.app.label(
                    human_message(self.draft.errors[path]), 13, color='warning_text'
                ),
                index=max(0, len(layout.children) - 1),
            )
        layout.add_widget(widget, index=max(0, len(layout.children) - 1))
        debug = getattr(self.app, 'debug', None)
        if debug is not None:
            debug.trace.attach_tree(popup)

    def save_draft(self):
        try:
            record, warnings = self.draft.validated()
        except InventoryError as error:
            self.settings.popup(str(error), [('Eingaben bearbeiten', self.form)])
            return

        def done(result):
            saved, warnings = result
            self.settings.refresh_integrity_notice()
            if warnings:
                self.settings.show_messages(
                    'Stück gespeichert – Hinweise',
                    [human_message(w['message']) for w in warnings],
                )
            else:
                self.record_menu(saved['id'])

        self.p.submit(lambda: self.store.put(record, edited=True), done)

    def assignments(self, item):
        actions = [
            ('Ausgerüstet bei …', lambda: self.choose_assignment(item, 'EQUIPPED')),
            ('Geplant in …', lambda: self.choose_assignment(item, 'PLANNED')),
        ]
        rows = [
            r
            for r in self.store.all_records()
            if r['record_type'] == 'ASSIGNMENT'
            and r['item_id'] == item['id']
            and r['id'] not in self.store.archived
        ]
        names = {
            r['CharacterID']: display_name(
                'CHARACTER',
                r['CharacterID'],
                r['CharacterName'],
                catalog=self.app.vm.catalog,
            )
            for r in self.app.vm.catalog['Characters']
        }
        builds = {r['id']: r['name'] for r in self.p.store.records}
        for row in rows:
            char = fact_value(row['character_id'])
            label = (
                'Ausgerüstet bei '
                if row['relationship'] == 'EQUIPPED'
                else 'Geplant in '
            )
            label += (
                names.get(char, 'Charakter aus Import')
                if row['relationship'] == 'EQUIPPED'
                else builds.get(
                    fact_value(row['build_id']), 'Vergleich fehlt – zurückgestellt'
                )
            )
            actions.append(
                (label, lambda row=row: self.assignment_details(item, deepcopy(row)))
            )
        actions.append(('Zurück', lambda: self.record_menu(item['id'])))
        self.settings.popup('Zuordnungen – Ark-Typ ist nur ein Hinweis', actions)

    def assignment_details(self, item, row):
        row['sources'][SOURCE_ID] = deepcopy(SOURCE)
        stage = fact_value(row['awakening_stage'])
        selection = fact_value(row['awakening_selection'])

        def save():
            self.p.submit(
                lambda: self.store.put(row, edited=True),
                lambda result: self.assignments(item),
            )

        def set_stage(value):
            row['awakening_stage'] = fact(value)
            row['awakening_selection'] = fact([]) if value == 0 else fact()
            self.assignment_details(item, row)

        self.settings.popup(
            'Charakterkontext der Zuordnung',
            [
                (
                    'Erwachen-Stufe: ' + ('unbekannt' if stage is None else str(stage)),
                    lambda: self.select(
                        'Charakter-Erwachen',
                        [('unbekannt', None)] + [(str(i), i) for i in range(7)],
                        set_stage,
                    ),
                ),
                (
                    'Erwachen-Plätze: '
                    + ('unbekannt' if selection is None else ', '.join(selection)),
                    lambda: self.awakening_slots(item, row),
                ),
                ('Zuordnung speichern', save),
                (
                    'Zuordnung archivieren',
                    lambda: self.p.submit(
                        lambda: self.store.archive(row['id']),
                        lambda _: self.assignments(item),
                    ),
                ),
                ('Abbrechen', lambda: self.assignments(item)),
            ],
        )

    def awakening_slots(self, item, row):
        stage = fact_value(row['awakening_stage'])
        if stage is None:
            self.settings.popup(
                'Zuerst die Charakter-Erwachen-Stufe wählen oder Plätze unbekannt lassen.',
                [('Zurück', lambda: self.assignment_details(item, row))],
            )
            return
        selected = list(fact_value(row['awakening_selection']) or [])

        def toggle(slot):
            values = selected[:]
            if slot in values:
                values.remove(slot)
            else:
                values.append(slot)
            row['awakening_selection'] = fact(sorted(values))
            self.awakening_slots(item, row)

        def unknown():
            row['awakening_selection'] = fact()
            self.assignment_details(item, row)

        actions = [
            (('✓ ' if slot in selected else '') + slot, lambda slot=slot: toggle(slot))
            for slot in ['A1', 'A2', 'A3', 'A4', 'A5', 'A6']
        ]
        if len(selected) == stage:
            actions.append(
                ('Auswahl übernehmen', lambda: self.assignment_details(item, row))
            )
        actions.extend(
            [
                ('Plätze unbekannt', unknown),
                ('Zurück', lambda: self.assignment_details(item, row)),
            ]
        )
        self.settings.popup(
            f'Charakter-Erwachen: {len(selected)} von {stage} Plätzen gewählt. Freie Auswahl, keine automatische Reihenfolge.',
            actions,
        )

    def choose_assignment(self, item, relationship):
        row = new_record('ASSIGNMENT', self.app.vm.catalog)
        row['item_id'] = item['id']
        row['relationship'] = relationship
        old = next(
            (
                r
                for r in self.store.records
                if r['record_type'] == 'ASSIGNMENT'
                and r['item_id'] == item['id']
                and r['relationship'] == 'EQUIPPED'
                and r['id'] not in self.store.archived
            ),
            None,
        )
        if relationship == 'EQUIPPED' and old:
            row = deepcopy(old)

        def save():
            self.p.submit(
                lambda: self.store.put(row, edited=True),
                lambda result: (
                    self.settings.show_messages(
                        'Zuordnung gespeichert', [w['message'] for w in result[1]]
                    )
                    if result[1]
                    else self.assignments(item)
                ),
            )

        def choose_char(value):
            if fact_value(row['character_id']) != value:
                row['awakening_stage'] = fact()
                row['awakening_selection'] = fact()
            row['sources'][SOURCE_ID] = deepcopy(SOURCE)
            row['character_id'] = fact(value)
            if relationship == 'EQUIPPED':
                row['build_id'] = fact(
                    state='EMPTY', reason='Tatsächliche Ausrüstung, kein Plan'
                )
                save()
            else:
                entries = [(r['name'], r['id']) for r in self.p.store.records]
                self.select('Gespeicherten Vergleich wählen', entries, choose_build)

        def choose_build(value):
            row['build_id'] = fact(value)
            save()

        self.select(
            'Charakter für die Zuordnung',
            [
                (
                    display_name(
                        'CHARACTER',
                        r['CharacterID'],
                        r['CharacterName'],
                        catalog=self.app.vm.catalog,
                    ),
                    r['CharacterID'],
                )
                for r in self.app.vm.catalog['Characters']
            ],
            choose_char,
        )

    def _adopt_visible(self, action, back):
        started_at = perf_counter()
        progress = self.settings.popup('Wird übernommen …', [('Schließen', back)])

        def work():
            work_started = perf_counter()
            try:
                result = {'count': action()}
            except Exception as error:
                result = {'error': error}
            result['work_ms'] = (perf_counter() - work_started) * 1000
            return result

        def finished(result):
            debug = getattr(self.app, 'debug', None)
            if debug is not None:
                debug.journal.emit(
                    'inventory_adoption',
                    duration_ms=round((perf_counter() - started_at) * 1000, 3),
                    work_ms=round(result['work_ms'], 3),
                    count=result.get('count'),
                    status='FAIL' if 'error' in result else 'PASS',
                )
            progress.dismiss(animation=False)
            if self.app.active_debug and self.app.active_debug[0] is progress:
                self.app.active_debug = None
            if 'error' in result:
                debug = getattr(self.app, 'debug', None)
                if debug is not None:
                    debug.journal.exception(result['error'], caught=True)
                self.settings.popup(
                    'Übernahme nicht abgeschlossen. ' + human_message(result['error']),
                    [('Zurück', back)],
                )
            else:
                self.settings.popup(
                    f'{result["count"]} Stücke übernommen', [('Zurück', back)]
                )

        # Submit only after the actual progress frame has been presented.
        from .selector_shell import after_first_flip

        after_first_flip(progress, lambda: self.p.submit(work, finished))

    def confirm_adopt_all(self):
        count = self.store.different_stamp_count()
        self.settings.popup(
            f'{count} Stücke einschließlich Archiv auf aktuellen Datenstand übernehmen?',
            [
                (
                    'Übernahme bestätigen',
                    lambda: self._adopt_visible(
                        lambda: self.store.adopt_all_data_stamps(confirmed=True),
                        self._menu,
                    ),
                ),
                ('Abbrechen', self._menu),
            ],
        )

    def confirm_adopt(self, record):
        self.settings.popup(
            'Stück ausdrücklich auf aktuellen Datenstand übernehmen?',
            [
                (
                    'Übernahme bestätigen',
                    lambda: self._adopt_visible(
                        lambda: self.store.adopt_data_stamp(
                            record['id'], confirmed=True
                        ),
                        lambda: self.record_menu(record['id']),
                    ),
                ),
                ('Abbrechen', lambda: self.record_menu(record['id'])),
            ],
        )

    def confirm_delete(self, record):
        self.p.flush()
        if self.console.store is None:
            from .console_plans import ConsolePlanStore

            def loaded(store):
                self.console.store = store
                self.confirm_delete(record)

            self.p.submit(
                lambda: ConsolePlanStore(self.app.user_data_dir).load(), loaded
            )
            return
        refs = self.references(record['id'])
        refs += [
            'Konsole: ' + name for name in self.console.store.references(record['id'])
        ]
        if self.console.store.read_only:
            refs.append(
                'Konsolenpläne nicht prüfbar; gespeicherte Plätze bleiben erhalten.'
            )
        self.info_dialog(
            'Endgültig löschen? Vergleichswerte bleiben erhalten.',
            refs or ['Keine betroffenen Vergleiche.'],
            [
                (
                    'Endgültiges Löschen bestätigen',
                    lambda: self.p.submit(
                        lambda: self.store.hard_delete(
                            record['id'],
                            confirmed=True,
                            references=refs,
                            acknowledged_refs=refs,
                        ),
                        lambda _: self.type_menu(record['record_type']),
                    ),
                ),
                ('Abbrechen', lambda: self.record_menu(record['id'])),
            ],
        )

    def references(self, identifier):
        records = list(self.p.store.records)
        if self.p.store.current:
            records.append(
                {**self.p.store.current, 'name': 'Aktueller Vergleich (automatisch)'}
            )
        return [
            r['name']
            for r in records
            if any(
                v.get('item_id') == identifier
                for v in r.get('inventory_refs', {}).values()
            )
        ]

    def choose_for_slot(self, slot):
        self.ensure(lambda: self.slot_menu(slot))

    def slot_menu(self, slot):
        title = 'Aktuelles Teil' if slot == 'x' else 'Neues Teil'
        actions = [
            (
                label,
                lambda kind=kind: self.show_list(
                    kind,
                    False,
                    callback=lambda identifier: self.preview_take(slot, identifier),
                ),
            )
            for kind, label in [
                ('MODULE', 'Modul wählen'),
                ('CARTRIDGE', 'Kassette wählen'),
                ('ARK', 'Ark wählen'),
            ]
        ]
        current = self.p.store.current or {}
        ref = current.get('inventory_refs', {}).get(slot)
        if ref:
            from .inventory_adapter import reference_status

            inputs = getattr(self.app.vm, 'item_' + slot)
            state = reference_status(
                ref,
                self.store.records,
                self.store.archived,
                inputs,
                checksum_matches=self.store.checksum_matches,
            )
            actions.insert(
                0,
                (
                    state + ' – Schnappschuss behalten',
                    lambda: self.settings.notice(
                        state + '; bisherige Werte bleiben erhalten.'
                    ),
                ),
            )
        actions.append(('Abbrechen', lambda: None))
        self.settings.popup(title + ' – aus Inventar wählen', actions)

    def info_dialog(self, title, lines, actions):
        from .responsive_scroll import ResponsiveScrollView

        popup = self.settings.popup(title, actions)
        scroll = ResponsiveScrollView(do_scroll_x=False)
        scroll.add_widget(self.app.label('\n'.join(lines), 14))
        layout = popup.children[0]
        layout.add_widget(scroll, index=max(0, len(layout.children) - 1))
        debug = getattr(self.app, 'debug', None)
        if debug is not None:
            debug.scroll_observer.attach(scroll, 'inventory:details')
        return popup

    def preview_take(self, slot, identifier):
        from .inventory_adapter import adapt_piece
        from .numeric_domains import NUMERIC_FIELDS

        record = next(r for r in self.store.records if r['id'] == identifier)
        profile = {
            **self.app.vm.release(),
            **self.app.vm.profile(),
            'ScalingStat': self.app.vm.input_scaling_stat(),
        }
        result = adapt_piece(record, profile, input_fields=NUMERIC_FIELDS, slot=slot)
        lines = [
            summary(record, self.app.vm.catalog),
            'Übernommen werden die Teilwerte. Fehlende Angaben bleiben unbekannt.',
        ]
        from . import texts as T

        lines.extend(
            T.field_label(field, profile.get('ScalingStat'), True)
            + ': '
            + str(value).replace('.', ',')
            for field, value in result['inputs'].items()
            if value is not None
        )
        lines.extend(dict.fromkeys(human_message(note) for note in result['notes']))

        def accept():
            def done(_):
                if self.app.vm.step == 3:
                    self.app.vm.calculate()
                self.app.render()
                self.settings.refresh_notice()
                self.settings.notice(
                    'Inventar-Schnappschuss übernommen. Nicht vorhandene Angaben bleiben unbekannt.'
                )

            self.p.adopt_inventory(slot, result, done)

        self.info_dialog(
            'Inventar-Teilwerte',
            lines,
            [
                ('Teilwerte übernehmen', accept),
                ('Abbrechen', lambda: self.slot_menu(slot)),
            ],
        )

    def export_menu(self):
        self.settings.popup(
            'Inventar exportieren',
            [
                ('Alles exportieren', lambda: self.prepare_export(None)),
                ('Nur Module', lambda: self.prepare_export('MODULE')),
                ('Nur Kassetten', lambda: self.prepare_export('CARTRIDGE')),
                ('Nur Arks', lambda: self.prepare_export('ARK')),
                ('Zurück', self.menu),
            ],
        )

    def prepare_export(self, kind):
        from datetime import datetime, timezone

        def ready(chunks):
            stamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f')
            self.export_queue = [
                (
                    payload,
                    f'NTE_Inventar_{stamp}'
                    + (f'_{i + 1:03d}' if len(chunks) > 1 else '')
                    + '.json',
                )
                for i, payload in enumerate(chunks)
            ]
            self.settings.popup(
                str(len(chunks))
                + ' Inventardatei(en). Über 2000 Datensätze werden aufgeteilt; nichts wird gekürzt.',
                [('Export bestätigen', self.export_next), ('Abbrechen', self.menu)],
            )

        self.p.submit(lambda: self.store.export(kind), ready)

    def export_next(self):
        if not self.export_queue:
            self.settings.notice('Alle Inventardateien bereitgestellt.')
            return
        from .document_delivery import offer_json

        payload, filename = self.export_queue[0]

        def done(success):
            if not success:
                self.settings.notice(
                    str(len(self.export_queue))
                    + ' Inventardatei(en) noch nicht exportiert; nichts gekürzt.'
                )
                return
            self.export_queue = self.export_queue[1:]
            if self.export_queue:
                self.settings.popup(
                    'Weitere '
                    + str(len(self.export_queue))
                    + ' Inventardatei(en) speichern?',
                    [('Nächste Datei', self.export_next), ('Später', self.menu)],
                )
            else:
                self.settings.notice('Inventar-Export bereitgestellt.')

        offer_json(self.settings, payload, filename, 'Inventar exportieren', done)

    def import_dialog(self):
        from .inventory_codec import MAX_BYTES

        self.settings.import_dialog(
            callback=self.import_payload, max_bytes=MAX_BYTES, kind='Inventar'
        )

    def import_payload(self, payload):
        if payload is None:
            return

        from .import_control import ImportControl
        from .import_ui import begin_import

        control = ImportControl()
        self.import_control = control

        def work(control):
            plan = self.store.plan_import(payload, control=control)
            control.check()
            if plan['conflicts']:
                return plan, None
            # One progress surface spans validation and commit. Replacing the
            # modal here could discard a real cancel tap during the handover.
            rows = self.store.apply_import(plan, {}, control=control)
            return plan, rows

        def ready(result):
            plan, rows = result
            if rows is None:
                self.import_plan = plan
                self.import_choices = {}
                self.resolve_conflict(0)
            else:
                self.present_import_result(plan, {}, control, rows)

        begin_import(
            self.settings,
            work,
            ready,
            kind='inventory',
            control=control,
        )

    def resolve_conflict(self, index):
        conflicts = self.import_plan['conflicts']
        if index >= len(conflicts):
            self.commit_import()
            return
        conflict = conflicts[index]
        incoming = conflict['incoming']
        label = summary(incoming, self.app.vm.catalog) + ' · ' + incoming['id'][-6:]

        def choose(choice):
            self.import_choices[incoming['id']] = choice
            self.resolve_conflict(index + 1)

        self.settings.popup(
            'Gleiche ID, anderer Inhalt: ' + label,
            [
                ('Vorhandenes Stück ersetzen', lambda: choose('replace')),
                ('Als eigene Kopie übernehmen', lambda: choose('copy')),
                ('Dieses Stück überspringen', lambda: choose('skip')),
                ('Gesamten Import abbrechen', self.cancel_import),
            ],
        )

    def cancel_import(self):
        self.import_control.cancel()
        self.p.emit(
            'import_stage',
            kind='inventory',
            result='cancelled',
            **self.import_control.snapshot(),
        )
        self.settings.notice('Import abgebrochen; nichts übernommen.')

    def commit_import(self):
        plan = self.import_plan
        choices = dict(self.import_choices)
        control = self.import_control

        def done(summary_rows):
            self.present_import_result(plan, choices, control, summary_rows)

        from .import_ui import begin_import

        begin_import(
            self.settings,
            lambda control: self.store.apply_import(plan, choices, control=control),
            done,
            kind='inventory_commit',
            control=control,
        )

    def present_import_result(self, plan, choices, control, summary_rows):
        details = [
            r['id']
            + ': '
            + outcome_label(r['result'])
            + ' – '
            + human_message(r['reason'])
            for r in summary_rows
        ]
        for record in plan['additions']:
            details.append(
                summary(record, self.app.vm.catalog)
                + ' · '
                + record['id'][-6:]
                + ': '
                + ('markiert' if record['modified'] else 'übernommen')
            )
        details.extend(
            str(r.get('id') or 'Datensatz ' + str(r.get('index', 0) + 1))
            + ': abgewiesen – '
            + human_message(r['reason'])
            for r in plan['rejected']
        )
        details.extend(
            r['record']['id'] + ': zurückgestellt – ' + r['reason']
            for r in plan['deferred']
        )
        details.extend(
            identifier + ': ' + human_message(warning['message'])
            for identifier, warnings in plan['diagnostics'].items()
            for warning in warnings
        )
        from .import_control import summary_counts, summary_text

        outcomes = []
        # The final validated records decide accepted/deferred, not merely
        # the preflight additions. Warnings are details, never extra pieces.
        old_summary = list(plan['summary'])
        outcomes.extend(old_summary)
        incoming = list(plan['additions'])
        stored_ids = {
            row['id']: row['stored_id'] for row in summary_rows if 'stored_id' in row
        }
        for conflict in plan['conflicts']:
            choice = choices[conflict['incoming']['id']]
            if choice == 'skip':
                outcomes.append({'result': 'übersprungen'})
            else:
                record = conflict['incoming']
                incoming.append({**record, 'id': stored_ids[record['id']]})
        deferred_ids = {d['record']['id'] for d in self.store.deferred}
        for record in incoming:
            outcomes.append(
                {
                    'result': 'zurückgestellt'
                    if record['id'] in deferred_ids
                    else 'markiert'
                    if record['modified']
                    else 'übernommen'
                }
            )
        outcomes.extend({'result': 'abgewiesen'} for _ in plan['rejected'])
        counts = summary_counts(outcomes)
        self.p.emit(
            'import_result',
            kind='inventory',
            **counts,
            **control.snapshot(),
        )
        self.settings.show_messages(
            'Inventar-Import – Ergebnis je Stück',
            details or ['Keine neuen Datensätze.'],
            summary=summary_text(counts),
        )
