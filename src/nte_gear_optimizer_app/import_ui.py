"""Import progress stays on the UI thread; all validation stays on the worker."""

from kivy.clock import Clock
from .import_control import ImportControl, ImportCancelled


def progress_text(state):
    if not state['total']:
        return 'Lese Datei …'
    phase = f'Schritt {state.get("step", 1)} von {state.get("steps", 1)}: '
    return (
        phase
        + state['stage']
        + ' '
        + f'{state["current"]:,} / {state["total"]:,}'.replace(',', '.')
    )


def begin_import(settings, action, done, *, kind, control=None):
    control = control or ImportControl()
    settings.import_control = control

    def cancel():
        if control.cancel():
            settings.notice('Import abgebrochen; nichts übernommen.')
        else:
            settings.notice(
                'Import wird bereits atomar gespeichert; Abbruch nicht mehr möglich.'
            )

    popup = settings.popup('Lese Datei …', [('Abbrechen', cancel)])
    # AppDialog's title remains above the cancel button; never rebuild the page.
    title = popup.children[0].children[-1]
    buttons = settings.app.active_debug[1]

    def update(_):
        state = control.snapshot()
        title.text = progress_text(state)
        buttons['Abbrechen'].disabled = state['committing']

    tick = Clock.schedule_interval(update, 1 / 30)

    def work():
        try:
            control.check()
            result = action(control)
            control.check()
            return 'ready', result
        except ImportCancelled:
            return 'cancelled', None
        except Exception as error:
            return 'error', str(error)

    def finish(outcome):
        tick.cancel()
        popup.dismiss(animation=False)
        if settings.app.active_debug and settings.app.active_debug[0] is popup:
            settings.app.active_debug = None
        state = control.snapshot()
        status, result = outcome
        # A cancel can win between the worker finishing and delivery on UI.
        if state['cancelled']:
            status = 'cancelled'
        settings.p.emit('import_stage', kind=kind, result=status, **state)
        if status == 'cancelled':
            settings.notice('Import abgebrochen; nichts übernommen.')
        elif status == 'error':
            settings.notice('Import nicht abgeschlossen: ' + result)
        else:
            done(result)

    settings.p.submit(work, finish)
    return control
