"""Separate first visible selector response from option widget construction."""

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.uix.widget import Widget


class SelectorShell(Widget):
    def __init__(self, entries):
        super().__init__()
        self.entries = entries
        self.scroll_y = 1
        self.scroll_timeout = 0
        self.scroll_distance = 0
        self._touch = None

    def rendered_rows(self):
        return []

    def close(self):
        pass


def after_first_flip(popup, populate):
    pending = [None]

    def cancel(*_):
        Window.unbind(on_flip=flipped)
        if pending[0] is not None:
            pending[0].cancel()

    def flipped(*_):
        Window.unbind(on_flip=flipped)
        pending[0] = Clock.schedule_once(lambda _: populate(), 0)

    popup.bind(on_dismiss=cancel)
    Window.bind(on_flip=flipped)
