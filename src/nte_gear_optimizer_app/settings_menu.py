"""Settings and local comparison actions; calculation stays in the ViewModel."""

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

    @property
    def p(self):
        return self.app.persistence

    def notice(self, text):
        if len(text) > 600:
            self.messages.extend(
                line for line in text.splitlines() if line not in self.messages
            )
            visible = text[:600] + ' … Weitere Hinweise in Einstellungen → Hinweise.'
        else:
            visible = text
        self.app.persistence_notice.text = visible
        self.app.debug.journal.emit('storage_notice', message=text)

    def refresh_notice(self):
        rows = self.p.status()
        self.notice('\n'.join(rows))

    def popup(self, title, actions):
        return self.app.debug.popup(title, actions, scroll_actions=True)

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
                    'Bildschirm anlassen · ' + self.app.debug.screen_awake.label(),
                    self.toggle_awake,
                )
            )
        actions += [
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
        metadata = self.app.debug.metadata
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

    def toggle_awake(self):
        enabled = not self.app.debug.screen_awake.requested

        def saved(_):
            self.app.debug.screen_awake.request(enabled)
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
        if self.app.numeric_mirror is not None:
            self.app.numeric_mirror.attach(self.name_input)
        # Outside the scrolling actions: name remains reachable above the IME.
        layout = popup.children[0]
        layout.add_widget(self.name_input, index=max(0, len(layout.children) - 1))
        self.app.debug.trace.attach_tree(popup)

    def save_as(self):
        self.prompt('Vergleich speichern – Name (max. 40 Zeichen)', '', self._save_name)

    def _save_name(self, raw):
        try:
            name = clean_name(raw)
        except StorageError as error:
            self.notice(str(error))
            self.save_as()
            return
        self.p.flush()
        exists = any(r['name'] == name for r in self.p.store.records)

        def save(overwrite):
            self.p.save_named(
                name,
                overwrite,
                lambda _: (self.notice('Vergleich gespeichert: ' + name), self.saved()),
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
            r['CharacterID']: r['CharacterName']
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

    def import_dialog(self):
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
                        title='Vergleiche importieren', filetypes=[('JSON', '*.json')]
                    )
                    if not path:
                        return None
                    with Path(path).open('rb') as stream:
                        return stream.read(MAX_BYTES + 1)
                finally:
                    root.destroy()

            self.p.submit(open_dialog, self.import_payload)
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
                    value & 255 for value in reader.read(activity, uri, MAX_BYTES)
                ),
                self.import_payload,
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

    def show_messages(self, title, messages):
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
                [('Zurück', lambda: self.show_messages(title, messages))],
            ),
        )

    def import_payload(self, payload):
        if payload is None:
            return

        def done(result):
            text = (
                str(len(result['records']))
                + ' übernommen, '
                + str(result['marked'])
                + ' markiert, '
                + str(len(result['rejected']))
                + ' abgewiesen'
            )
            details = [r['reason'] for r in result['rejected']] + result['notices']
            self.notice(text)
            actions = [('Schließen', lambda: None)]
            if details:
                self.messages.extend(details)
                actions.insert(
                    0,
                    (
                        'Gründe und Hinweise anzeigen',
                        lambda: self.show_messages('Importhinweise', details),
                    ),
                )
            self.popup(text, actions)

        self.p.submit(lambda: self.p.store.import_file(payload), done)
