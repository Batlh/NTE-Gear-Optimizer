"""Explicit Android EditorInfo flags; no parsing or global Window changes."""

INTEGER_FLAGS = 2  # InputType.TYPE_CLASS_NUMBER
DECIMAL_SIGNED_FLAGS = 2 | 4096 | 8192


def flags_for(widget):
    return (
        INTEGER_FLAGS
        if getattr(widget, '_nte_integer_only', False)
        else DECIMAL_SIGNED_FLAGS
    )


class NumericKeyboard:
    """Apply only on native keyboard creation or an actual flag change."""

    def __init__(self, apply, emit):
        self.apply = apply
        self.emit = emit
        self.last = None
        self.locale_probe_state = {'status': 'NOT_REQUESTED'}

    def configure(self, widget, new_keyboard):
        flags = flags_for(widget)
        if new_keyboard or flags != self.last:
            self.apply(flags)
            self.last = flags
            self.emit('numeric_keyboard_flags_requested', flags=flags)


def android_keyboard(emit):
    from android.runnable import run_on_ui_thread
    from jnius import autoclass

    activity = autoclass('org.kivy.android.PythonActivity')

    @run_on_ui_thread
    def apply(flags):
        try:
            # Pinned p4a SDL2 PythonActivity changes InputType and restarts
            # the existing editor; no hide/show or keyboard ownership change.
            activity.changeKeyboard(flags)
            emit('numeric_keyboard_flags_applied', flags=flags)
        except Exception as error:
            from .debug_journal import private_traceback

            emit('numeric_keyboard_flags_failed', error=private_traceback(error))

    bridge = NumericKeyboard(apply, emit)

    @run_on_ui_thread
    def probe_locale_hint():
        try:
            editor = activity.mActivity.getCurrentFocus()
            locale = str(
                activity.mActivity.getResources()
                .getConfiguration()
                .getLocales()
                .toLanguageTags()
            )
            text_view = autoclass('java.lang.Class').forName('android.widget.TextView')
            if editor is None:
                result = {'status': 'NO_FOCUSED_EDITOR', 'system_locale': locale}
            elif not text_view.isInstance(editor):
                result = {
                    'status': 'UNSUPPORTED_SDL_VIEW',
                    'editor_class': str(editor.getClass().getName()),
                    'system_locale': locale,
                }
            else:
                from jnius import cast

                view = cast('android.widget.TextView', editor)
                view.setImeHintLocales(
                    autoclass('android.os.LocaleList').forLanguageTags('de-DE')
                )
                manager = cast(
                    'android.view.inputmethod.InputMethodManager',
                    activity.mActivity.getSystemService('input_method'),
                )
                manager.restartInput(editor)
                result = {
                    'status': 'REQUESTED_SAMSUNG_UNVERIFIED',
                    'editor_class': str(editor.getClass().getName()),
                    'system_locale': locale,
                }
            bridge.locale_probe_state = result
            emit('numeric_locale_probe', **result)
        except Exception as error:
            bridge.locale_probe_state = {
                'status': 'UNVERIFIED_ERROR',
                'error_type': type(error).__name__,
            }
            emit('numeric_locale_probe', **bridge.locale_probe_state)

    bridge.probe_locale_hint = probe_locale_hint
    return bridge
