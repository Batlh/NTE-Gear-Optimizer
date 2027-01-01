"""Settings and local comparison actions; calculation stays in the ViewModel."""

from .game_names import display_name

from .data_stamps import is_current_stamp

from datetime import datetime, timezone
from pathlib import Path
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.utils import platform
from .comparison_storage import MAX_BYTES, StorageError, clean_name, snapshot
from .design_widgets import DesignTextInput


class SettingsMenu:
    def __init__(self, app):
        self.app = app
        self.name_input = None
        self.document_callback = None
        self.document_busy = False
        self.messages = []
        from .app_dialog import AppDialog

        self.dialog = AppDialog(app)

    @property
    def p(self):
        return self.app.persistence

    def notice(self, text):
        if len(text.splitlines()) > 1:
            self.messages.extend(
                line for line in text.splitlines() if line not in self.messages
            )
            important = [
                line
                for line in text.splitlines()
                if any(
                    word in line.casefold()
                    for word in (
                        'nicht gespeichert',
                        'nicht geladen',
                        'fehlgeschlagen',
                        'verändert',
                    )
                )
            ]
            text = (
                ' · '.join(important)
                + (' · ' if important else '')
                + 'Weitere Hinweise: Einstellungen → Hinweise.'
            )
        if len(text) > 600:
            self.messages.extend(
                line for line in text.splitlines() if line not in self.messages
            )
            visible = text[:600] + ' … Weitere Hinweise in Einstellungen → Hinweise.'
        else:
            visible = text
        self.app.persistence_notice.text = visible
        self._notice_height(self.app.persistence_notice)
        self.refresh_integrity_notice()
        debug = getattr(self.app, 'debug', None)
        if debug is not None:
            debug.journal.emit('storage_notice', message_length=len(text))

    def refresh_integrity_notice(self):
        current = self.p.store.current
        stamp_button = getattr(self.app, 'data_stamp_notice', None)
        is_foreign = bool(
            current and not is_current_stamp(self.app.vm.catalog, current['data_stamp'])
        )
        if stamp_button is not None:
            stamp_button.height = dp(40) if is_foreign else 0
            stamp_button.opacity = 1 if is_foreign else 0
            stamp_button.disabled = not is_foreign
            root = getattr(self.app, 'root_box', None)
            if root is not None:
                if is_foreign and stamp_button.parent is None:
                    root.add_widget(
                        stamp_button,
                        index=root.children.index(self.app.integrity_notice) + 1,
                    )
                elif not is_foreign and stamp_button.parent is root:
                    root.remove_widget(stamp_button)

        rows = []
        if current:
            if current['modified']:
                rows.append('⚠ verändert – Herkunft oder Prüfsumme abweichend')
            from .comparison_storage import data_stamp

            if not is_current_stamp(self.app.vm.catalog, current['data_stamp']):
                if stamp_button is None:
                    rows.append('⚠ anderer Datenstand – Ergebnis vorläufig')
        inventory = getattr(self.app, 'inventory_menu', None)
        store = getattr(inventory, 'store', None)
        if current and current.get('inventory_refs') and store is None:
            rows.append('Inventarbezüge werden geprüft; Schnappschuss bleibt erhalten.')
        if current:
            for slot, ref in current.get('inventory_refs', {}).items():
                label = 'Aktuelles Teil' if slot == 'x' else 'Neues Teil'
                if not is_current_stamp(self.app.vm.catalog, ref['data_stamp']):
                    rows.append(
                        '⚠ ' + label + ': anderer Datenstand – Ergebnis vorläufig'
                    )
                if store is not None and store.read_only:
                    rows.append(
                        '⚠ Inventar nicht lesbar – Schnappschuss bleibt erhalten'
                    )
                if store is not None and not store.read_only:
                    from .inventory_adapter import reference_status

                    status = reference_status(
                        ref,
                        store.records,
                        store.archived,
                        getattr(self.app.vm, 'item_' + slot),
                        checksum_matches=store.checksum_matches,
                    )
                    piece = next(
                        (r for r in store.records if r['id'] == ref['item_id']), None
                    )
                    if piece is not None and piece['modified']:
                        rows.append('⚠ ' + label + ': Inventarstück verändert')
                    if status != 'Inventar-Schnappschuss unverändert':
                        rows.append(
                            '⚠ '
                            + label
                            + ': '
                            + status
                            + ' – Schnappschuss bleibt erhalten'
                        )
        rows = list(dict.fromkeys(rows))
        if len(rows) > 1:
            self.messages.extend(line for line in rows if line not in self.messages)
            rows = ['Hinweise zum offenen Vergleich: Einstellungen → Hinweise.']
        self.app.integrity_notice.text = '\n'.join(rows)
        self._notice_height(self.app.integrity_notice)

    def confirm_adopt_stamp(self):
        self.popup(
            'Diesen Vergleich ausdrücklich auf den aktuellen Datenstand übernehmen?',
            [
                (
                    'Übernahme bestätigen',
                    lambda: self.p.submit(
                        lambda: self.p.store.adopt_current_data_stamp(confirmed=True),
                        lambda _: self.refresh_notice(),
                    ),
                ),
                ('Abbrechen', self.menu),
            ],
        )

    @staticmethod
    def _notice_height(widget):
        # Empty labels reserve no content area. Bind after the general label
        # factory's minimum so later texture changes obey the same rule.
        if not getattr(widget, '_nte_compact_notice', False):
            widget.bind(
                texture_size=lambda w, size: setattr(
                    w, 'height', max(dp(32), size[1] + dp(8)) if w.text else 0
                )
            )
            widget._nte_compact_notice = True
        widget.texture_update()
        widget.height = (
            max(dp(32), widget.texture_size[1] + dp(8)) if widget.text else 0
        )

    def refresh_notice(self):
        rows = self.p.status()
        self.notice('\n'.join(rows))

    def popup(self, title, actions):
        return self.dialog.popup(title, actions, scroll_actions=True)

    def menu(self):
        # A semantic invocation must obey the same modal boundary as a tap.
        if self.app.active_selector is not None or self.app.active_debug is not None:
            return
        self.p.completed_change()
        actions = []
        # Desktop has no foreground Android Window flag: hide the no-op.
        if platform == 'android':
            actions.append(
                (
                    'Bildschirm anlassen · ' + self.app.screen_awake.label(),
                    self.toggle_awake,
                )
            )
        if self.p.store.current is not None:
            actions.append(
                ('Auf aktuellen Datenstand übernehmen', self.confirm_adopt_stamp)
            )
        actions += [
            ('Spielnamen', self.game_names_menu),
            ('Inventar', self.app.inventory_menu.menu),
            ('Neuer Vergleich', self.new_comparison),
            ('Vergleich speichern unter …', self.save_as),
            ('Gespeicherte Vergleiche', self.saved),
            ('Alle Vergleiche exportieren', lambda: self.export(None)),
            ('Vergleiche importieren', self.import_dialog),
            ('Schließen', lambda: None),
        ]
        if self.messages or self.p.store.notices:
            actions.insert(
                -1,
                (
                    'Hinweise',
                    lambda: self.show_messages(
                        'Speicherhinweise',
                        list(dict.fromkeys(self.messages + self.p.store.notices)),
                    ),
                ),
            )
        debug = getattr(self.app, 'debug', None)
        metadata = debug.metadata if debug is not None else {}
        catalog = self.app.vm.catalog
        version = metadata.get('app_version', '0.29.0 2C-1 (Entwicklung)')
        self.popup(
            'Einstellungen\n'
            + version
            + '\nDatenstand '
            + catalog['Patch']
            + ' · '
            + catalog['PayloadSHA256'][:12],
            actions,
        )

    def game_names_menu(self):
        from .game_names import available_languages, bundled_names, bundled_supports

        choices = available_languages(bundled_names(), bundled_supports)
        labels = {
            'de': 'Deutsch',
            'en': 'English',
            'fr': 'Français',
            'es': 'Español',
            'ru': 'Русский',
            'ja': '日本語',
            'ko': '한국어',
            'zh-Hans': '简体中文',
            'zh-Hant': '繁體中文',
        }
        return self.popup(
            'Spielnamen',
            [
                (
                    labels.get(lang, lang),
                    lambda language=lang: self.choose_game_names(language),
                )
                for lang in choices
            ]
            + [('Schließen', lambda: None)],
        )

    def choose_game_names(self, language):
        from .game_names import select_language

        def saved(_):
            select_language(language)
            inventory = self.app.inventory_menu
            if inventory.store is not None:
                inventory.card_preparer.start(
                    inventory.store.records, self.app.vm.catalog, language
                )
            self.app.render()

        self.p.submit(
            lambda: self.p.store.save_settings(
                self.p.store.keep_screen_on, game_names_language=language
            ),
            saved,
        )

    def toggle_awake(self):
        enabled = not self.app.screen_awake.requested

        def saved(_):
            self.app.screen_awake.request(enabled)
            self.menu()

        self.p.submit(lambda: self.p.store.save_settings(enabled), saved)

    def prompt(self, title, initial, accept):
        popup = self.popup(
            title,
            [
                ('Speichern', lambda: accept(self.name_input.text)),
                ('Abbrechen', self.saved),
            ],
        )
        self.name_input = DesignTextInput(
            text=initial,
            multiline=False,
            font_name='NTEText',
            size_hint_y=None,
            height=dp(52),
        )
        self.name_input._nte_textual = True
        self.name_input._nte_diagnostic_label = 'Vergleichsname'
        if self.app.numeric_mirror is not None:
            self.app.numeric_mirror.attach(self.name_input)
        # Outside the scrolling actions: name remains reachable above the IME.
        layout = popup.children[0]
        layout.add_widget(self.name_input, index=max(0, len(layout.children) - 1))
        if getattr(self.app, 'debug', None) is not None:
            self.app.debug.trace.attach_tree(popup)

    def new_comparison(self):
        from .comparison_actions import has_unsaved

        if not has_unsaved(self.app.vm, self.p.store):
            self._start_new()
            return
        self.popup(
            'Neuer Vergleich? Deine bisherigen Eingaben sind noch nicht gespeichert.',
            [
                ('Speichern und neu beginnen', self._save_before_new),
                ('Ohne Speichern neu beginnen', self._start_new),
                ('Abbrechen', self.menu),
            ],
        )

    def _save_before_new(self):
        self.prompt(
            'Vergleich speichern – Name (max. 40 Zeichen)',
            '',
            lambda raw: self._save_name(raw, on_saved=self._start_new),
        )

    def _start_new(self):
        from .comparison_actions import start_new, saved_comparison_notice
        from .comparison_storage import restore
        from .viewmodel import ComparisonViewModel

        self.p.flush()
        saved_notice = saved_comparison_notice(self.app.vm, self.p.store)
        fresh = ComparisonViewModel(self.app.vm.catalog)

        def saved(record):
            restore(self.app.vm, record['state'])
            self.p.edited = False
            self.p.last_state = snapshot(self.app.vm)
            self.p.pending = None
            self.app.persistence_notice._nte_diagnostic_label = (
                'comparison_saved_notice'
            )
            self.app.persistence_notice._nte_textual = True
            self.notice(saved_notice)
            self.app.render()
            page = getattr(self.app, 'active_page', None)
            if page is not None:
                page['scroll_y'] = 1
            scroll = self.app.scroll
            scroll.scroll_y = 1

            def at_top(dt):
                if self.app.scroll is scroll and self.app.vm.step == 0:
                    scroll.scroll_y = 1

            Clock.schedule_once(at_top, 0)

        self.p.submit(lambda: start_new(fresh, self.p.store), saved)

    def save_as(self):
        self.prompt('Vergleich speichern – Name (max. 40 Zeichen)', '', self._save_name)

    def _save_name(self, raw, on_saved=None):
        try:
            name = clean_name(raw)
        except StorageError as error:
            self.notice(str(error))
            if on_saved is None:
                self.save_as()
            else:
                self._save_before_new()
            return
        self.p.flush()
        exists = any(r['name'] == name for r in self.p.store.records)

        def save(overwrite):
            self.p.save_named(
                name,
                overwrite,
                lambda _: (
                    on_saved()
                    if on_saved is not None
                    else (self.notice('Vergleich gespeichert: ' + name), self.saved())
                ),
            )

        if exists:
            self.popup(
                '„' + name + '“ überschreiben?',
                [('Überschreiben', lambda: save(True)), ('Abbrechen', self.saved)],
            )
        else:
            save(False)

    def saved(self):
        self.p.flush()
        names = {
            r['CharacterID']: display_name(
                'CHARACTER',
                r['CharacterID'],
                r['CharacterName'],
                catalog=self.app.vm.catalog,
            )
            for r in self.app.vm.catalog['Characters']
        }
        records = sorted(self.p.store.records, key=lambda r: r['name'].casefold())
        entries = []
        for r in records:
            label = (
                r['name']
                + ' · '
                + names.get(r['state']['character_id'], 'Ohne Charakter')
                + ' · '
                + r['updated_utc'][:10]
            )
            if r['modified']:
                label += ' · verändert'
            entries.append((label, r['id']))
        title = 'Gespeicherte Vergleiche (' + str(len(entries)) + ')'
        self.app.selector_specs[title] = (entries, None)
        self.app.open_selector(title, entries, self.record_menu)

    def record_menu(self, identifier):
        r = next(r for r in self.p.store.records if r['id'] == identifier)
        self.popup(
            r['name'],
            [
                ('Laden', lambda: self.load(identifier)),
                (
                    'Umbenennen',
                    lambda: self.prompt(
                        'Neuer Name',
                        r['name'],
                        lambda name: self.rename(identifier, name),
                    ),
                ),
                ('Exportieren', lambda: self.export(identifier)),
                ('Löschen', lambda: self.confirm_delete(identifier)),
                ('Zurück', self.saved),
            ],
        )

    def load(self, identifier):
        self.app.dismiss_keyboard()
        self.p.load_named(identifier)
        if self.app.vm.step == 3:
            self.app.vm.calculate()
        self.app.render()
        self.refresh_notice()

    def rename(self, identifier, name):
        self.p.submit(
            lambda: self.p.store.rename(identifier, name), lambda _: self.saved()
        )

    def confirm_delete(self, identifier):
        self.popup(
            'Vergleich wirklich löschen?',
            [
                (
                    'Löschen bestätigen',
                    lambda: self.p.submit(
                        lambda: self.p.store.delete(identifier), lambda _: self.saved()
                    ),
                ),
                ('Abbrechen', self.saved),
            ],
        )

    def export(self, identifier):
        self.p.flush()

        def choose(payload):
            filename = (
                'NTE_Vergleiche_'
                + datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f')
                + '.json'
            )
            if platform == 'android':
                # Reuse the established FileProvider and downloads delivery;
                # MIME and chooser labels are JSON-specific for this action.
                from .debug_export import (
                    android_share_context,
                    android_share,
                    android_download,
                )

                context = android_share_context()
                self.popup(
                    'Vergleiche exportieren',
                    [
                        (
                            'Teilen oder speichern',
                            lambda: self.p.submit(
                                lambda: android_share(
                                    payload.decode('utf-8'),
                                    filename,
                                    context=context,
                                    mime='application/json',
                                    chooser_title='Vergleiche teilen oder speichern',
                                ),
                                lambda _: self.notice('Export bereit'),
                            ),
                        ),
                        (
                            'In Downloads speichern',
                            lambda: self.p.submit(
                                lambda: android_download(
                                    payload.decode('utf-8'),
                                    filename,
                                    mime='application/json',
                                ),
                                lambda path: self.notice('Export: ' + path),
                            ),
                        ),
                        ('Abbrechen', self.menu),
                    ],
                )
            else:

                def save_dialog():
                    import tkinter as tk
                    from tkinter import filedialog

                    root = tk.Tk()
                    root.withdraw()
                    try:
                        path = filedialog.asksaveasfilename(
                            title='Vergleiche exportieren',
                            initialfile=filename,
                            defaultextension='.json',
                            filetypes=[('JSON', '*.json')],
                        )
                        if path:
                            with Path(path).open('wb') as stream:
                                stream.write(payload)
                        return 'Export gespeichert' if path else 'Export abgebrochen'
                    finally:
                        root.destroy()

                self.p.submit(save_dialog, self.notice)

        self.p.submit(lambda: self.p.store.export(identifier), choose)

    def import_dialog(self, *, callback=None, max_bytes=MAX_BYTES, kind='Vergleiche'):
        accept = callback or self.import_payload
        if self.document_busy:
            self.notice('Dateiauswahl bereits offen')
            return
        if platform != 'android':

            def open_dialog():
                import tkinter as tk
                from tkinter import filedialog

                root = tk.Tk()
                root.withdraw()
                try:
                    path = filedialog.askopenfilename(
                        title=kind + ' importieren', filetypes=[('JSON', '*.json')]
                    )
                    if not path:
                        return None
                    with Path(path).open('rb') as stream:
                        return stream.read(max_bytes + 1)
                finally:
                    root.destroy()

            self.p.submit(open_dialog, accept)
            return
        from android import activity as android_activity
        from android.runnable import run_on_ui_thread
        from jnius import autoclass

        activity = autoclass('org.kivy.android.PythonActivity').mActivity
        intent_type = autoclass('android.content.Intent')
        intent = intent_type(intent_type.ACTION_OPEN_DOCUMENT)
        intent.setType('application/json')
        intent.addCategory(intent_type.CATEGORY_OPENABLE)
        code = 27501
        self.document_busy = True

        def result(request, status, data):
            if request != code:
                return
            android_activity.unbind(on_activity_result=result)
            self.document_callback = None
            self.document_busy = False
            if status != -1 or data is None:
                Clock.schedule_once(lambda _: self.notice('Import abgebrochen'), 0)
                return
            uri = str(data.getData().toString())
            reader = autoclass('io.github.batlh.nte_gear_optimizer.NteDocumentReader')
            self.p.submit(
                lambda: bytes(
                    value & 255 for value in reader.read(activity, uri, max_bytes)
                ),
                accept,
            )

        self.document_callback = result
        android_activity.bind(on_activity_result=result)

        @run_on_ui_thread
        def launch():
            try:
                activity.startActivityForResult(intent, code)
            except Exception as error:
                android_activity.unbind(on_activity_result=result)
                self.document_busy = False
                message = str(error)
                Clock.schedule_once(
                    lambda _: self.notice('Dateiauswahl fehlgeschlagen: ' + message), 0
                )

        launch()

    def show_messages(self, title, messages, *, summary=None, on_close=None):
        entries = [
            (str(i + 1) + '. ' + message[:200], str(i))
            for i, message in enumerate(messages)
        ]
        self.app.selector_specs[title] = (entries, None)
        self.app.open_selector(
            title,
            entries,
            lambda identifier: self.popup(
                messages[int(identifier)][:2000],
                [
                    (
                        'Zurück',
                        lambda: self.show_messages(
                            title, messages, summary=summary, on_close=on_close
                        ),
                    )
                ],
            ),
            close_label='Schließen',
            summary=summary,
            inventory_pool=True,
            private=True,
            on_cancel=on_close,
        )

    def import_payload(self, payload):
        if payload is None:
            return
        from .import_ui import begin_import
        from .import_control import summary_counts, summary_text

        def done(result):
            counts = summary_counts(result['summary'])
            text = summary_text(counts)
            from .presentation_messages import human_message

            details = [
                r['name'] + ': ' + r['result'] + ' – ' + human_message(r['reason'])
                for r in result['summary']
            ] + result['notices']
            self.p.emit(
                'import_result',
                kind='comparisons',
                **counts,
                **control.snapshot(),
            )
            self.notice(text)
            self.show_messages('Import – Ergebnis je Vergleich', details, summary=text)

        control = begin_import(
            self,
            lambda control: self.p.store.import_file(payload, control=control),
            done,
            kind='comparisons',
        )
