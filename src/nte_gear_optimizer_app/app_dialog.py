"""Ordinary app dialogs work independently of the debug tool."""

import weakref
from types import SimpleNamespace
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.modalview import ModalView
from .design_tokens import rgba


class AppDialog:
    def __init__(self, app):
        self.app = app
        debug = getattr(app, 'debug', None)
        self.journal = getattr(
            debug, 'journal', SimpleNamespace(exception=lambda *a, **k: None)
        )
        self.trace = getattr(
            debug, 'trace', SimpleNamespace(attach_tree=lambda *a: None)
        )
        self.scroll_observer = getattr(
            debug, 'scroll_observer', SimpleNamespace(attach=lambda *a: None)
        )
        self.variants = getattr(debug, 'variants', None)

    def update_buffer_warning(self):
        pass

    def menu(self):
        self.app.settings_menu.menu()

    def popup(self, title, actions, *, scroll_actions=False):
        scroll_actions = scroll_actions or len(actions) > 3
        self.app.dismiss_keyboard()
        popup = ModalView(
            size_hint=(0.95, 0.88),
            auto_dismiss=False,
            background='',
            background_color=rgba('surface'),
        )
        layout = BoxLayout(orientation='vertical', padding=dp(12), spacing=dp(8))
        layout.add_widget(self.app.label(title))
        buttons = {}
        self.app.active_debug_scroll = None
        action_layout = layout
        if scroll_actions:
            from .responsive_scroll import ResponsiveScrollView

            scroll = ResponsiveScrollView(do_scroll_x=False)
            action_layout = BoxLayout(
                orientation='vertical', spacing=dp(8), size_hint_y=None
            )
            action_layout.bind(minimum_height=action_layout.setter('height'))
            scroll.add_widget(action_layout)
            layout.add_widget(scroll)
            self.app.active_debug_scroll = scroll
            self.scroll_observer.attach(scroll, 'debug_variants')
        for label, action in actions:

            def selected(action=action):
                popup.dismiss(animation=False)
                self.app.active_debug = None
                self.app.active_debug_scroll = None
                try:
                    action()
                except Exception as error:
                    self.journal.exception(error, caught=True)
                    self.popup(
                        'Aktion nicht abgeschlossen. Bitte den Hinweis prüfen.',
                        [('Zurück', self.menu)],
                    )

            button = self.app.button(label, selected)
            buttons[label] = button
            # All debug actions wrap; height follows the actual text texture.
            button.shorten = False
            button.halign = 'center'
            button.valign = 'middle'
            button.size_hint_y = None
            button.bind(
                width=lambda w, width: setattr(
                    w, 'text_size', (max(dp(1), width - dp(24)), None)
                )
            )
            button.bind(
                texture_size=lambda w, size: setattr(
                    w, 'height', max(dp(52), size[1] + dp(20))
                )
            )
            button.text_size = (max(dp(1), button.width - dp(24)), None)
            action_layout.add_widget(button)
        popup.add_widget(layout)
        self.app.active_debug = (popup, buttons)
        self.warning_panel = (weakref.ref(popup), weakref.ref(layout), None)
        self.update_buffer_warning()
        if getattr(self, 'variants', None) is not None:
            self.variants.register_modal(popup)
        popup.open(animation=False)
        self.trace.attach_tree(popup)
        return popup
