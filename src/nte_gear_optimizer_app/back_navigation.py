"""Back consumes only the topmost active UI layer; no calculation gates."""


def back_action(keyboard_open, dialog_open, step):
    if keyboard_open:
        return 'KEYBOARD'
    if dialog_open:
        return 'DIALOG'
    if step > 0:
        return 'PREVIOUS_STEP'
    return 'ANDROID_DEFAULT'


def dialog_cancel_label(labels):
    for label in ('Abbrechen', 'Zurück', 'Schließen'):
        if label in labels:
            return label
    return None


class ExitConfirmation:
    """Monotonic two-press window, independent of Kivy and wall-clock changes."""

    def __init__(self, now=None):
        from time import monotonic

        self.now = now or monotonic
        self.first = None

    def press(self):
        current = self.now()
        if self.first is not None and 0 <= current - self.first < 2:
            self.first = None
            return 'EXIT'
        self.first = current
        return 'NOTICE'
