"""User-selected JSON delivery, reusing the accepted native file providers."""

from pathlib import Path
from kivy.utils import platform


def offer_json(settings, payload, filename, title, done):
    p = settings.p
    if platform == 'android':
        from .debug_export import android_share_context, android_share, android_download

        context = android_share_context()

        def shared(_):
            settings.notice('Datei an Teilen-Menü übergeben; Ablage dort bestätigen.')
            done(True)

        settings.popup(
            title + '\n' + filename,
            [
                (
                    'Teilen oder speichern',
                    lambda: p.submit(
                        lambda: android_share(
                            payload.decode('utf-8'),
                            filename,
                            context=context,
                            mime='application/json',
                            chooser_title=title,
                        ),
                        shared,
                    ),
                ),
                (
                    'In Downloads speichern',
                    lambda: p.submit(
                        lambda: android_download(
                            payload.decode('utf-8'), filename, mime='application/json'
                        ),
                        lambda path: (settings.notice('Export: ' + path), done(True)),
                    ),
                ),
                ('Abbrechen', lambda: done(False)),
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
                    title=title,
                    initialfile=filename,
                    defaultextension='.json',
                    filetypes=[('JSON', '*.json')],
                )
                if path:
                    with Path(path).open('wb') as stream:
                        stream.write(payload)
                return path
            finally:
                root.destroy()

        p.submit(
            save_dialog,
            lambda path: (
                settings.notice(
                    'Export gespeichert: ' + path if path else 'Export abgebrochen'
                ),
                done(bool(path)),
            ),
        )
