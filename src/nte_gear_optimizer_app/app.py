"""Thin Kivy bindings; no calculation formulas live in widgets."""

import os
from time import perf_counter
import json
from pathlib import Path
from importlib.resources import files
from kivy.config import Config

from kivy.utils import platform as KIVY_PLATFORM
from .input_config import configure_input

configure_input(Config, KIVY_PLATFORM)
from .frame_policy import configure_frame_policy

FRAME_POLICY = configure_frame_policy(Config, KIVY_PLATFORM)
Config.set('kivy', 'exit_on_escape', '0')
if os.environ.get('NTE_TEST_MODE') == 'smoke':
    Config.set('graphics', 'width', '900')
    Config.set(
        'graphics', 'height', '700' if __import__('sys').platform == 'win32' else '980'
    )
from kivy.app import App
from kivy.clock import Clock
from kivy.core.text import LabelBase
from kivy.core.window import Window
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from .responsive_scroll import ResponsiveScrollView
from .recycled_selector import RecycledSelector
from kivy.uix.modalview import ModalView
from kivy.graphics import Color, Rectangle, RoundedRectangle
from kivy.uix.image import Image
from .design_tokens import rgba, result_sections
from .design_widgets import (
    DesignButton,
    DesignTextInput,
    ResultCard,
    VerdictMark,
    StepSegments,
)
from kivy.uix.textinput import TextInput
from .viewmodel import (
    ComparisonViewModel,
    numeric_hint,
    ark_level_hint,
    finish_numeric_edit,
)
from .legacy_reference import load_extended_catalog, filter_arks, ark_display_name
from .game_names import display_name, name_signature
from . import texts as T
from .performance import timed

from .frame_profile import install_layout_hook, phase

install_layout_hook()

FONT = str(files('nte_gear_optimizer_app').joinpath('assets/DejaVuSans.ttf'))
BOLD_FONT = str(files('nte_gear_optimizer_app').joinpath('assets/DejaVuSans-Bold.ttf'))
LabelBase.register(name='NTEText', fn_regular=FONT, fn_bold=BOLD_FONT)


class ComparisonApp(App):
    title = T.TITLE
    icon = str(
        files('nte_gear_optimizer_app').joinpath('assets/icons/kiwi_icon_512.png')
    )

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.vm = ComparisonViewModel(catalog=load_extended_catalog())
        from .ark_types import load_character_ark_types

        self.character_ark_type_mappings = load_character_ark_types()
        self.show_all_arks = False
        from .load_mode import LoadMode

        self.load_mode = LoadMode({})
        self.load_fields = {}
        self.load_commas = {}
        self.inputs = {}
        self.syncing_input_values = False
        self.white_box = None
        self.zero_buttons = []
        self.smoke_index = 0
        self.details_expanded = False
        self.clarification_expanded = False
        self.show_all_values = False
        self.input_hints = {}
        self.decimal_buttons = {}
        self.active_selector = None
        self.active_debug = None
        self.active_debug_scroll = None
        self.debug = None
        self.persistence = None
        self.settings_menu = None
        self.exit_confirmation = None
        self.keyboard_session = None
        self.numeric_mirror = None
        self.keyboard_viewport = None
        self.active_touches = set()
        self.focus_scroll_event = None
        self.page_records = {}
        self.active_page = None
        self.building_page = None
        self.factory_counts = {}
        from .result_warmup import ResultTextureWarmup

        self.result_warmup = ResultTextureWarmup(
            Clock,
            self.warmup_busy,
            lambda body: self.vm.step == 3 and self.body is body,
            self.warmup_event,
        )

    def warmup_busy(self):
        return bool(
            self.active_touches
            or (
                self.debug is not None
                and self.debug.scroll_observer.metrics.current is not None
            )
        )

    def warmup_event(self, event, **fields):
        if self.debug is not None:
            self.debug.journal.emit(event, **fields)

    def factory_key(self, kind, explicit=None):
        if self.building_page is None:
            return None
        index = self.factory_counts.get(kind, 0)
        self.factory_counts[kind] = index + 1
        return (kind, explicit if explicit is not None else index)

    def label(self, text, size=16, *, cache_key=None, bold=False, color='text'):
        key = self.factory_key('label', cache_key)
        if key is not None and key in self.building_page['controls']:
            label = self.building_page['controls'][key]
            if label.text != text:
                label.text = text
            label.font_size = sp(size)
            label.bold = bold
            label.color = rgba(color)
            return label
        label = Label(
            text=text,
            font_name='NTEText',
            bold=bold,
            color=rgba(color),
            font_size=sp(size),
            halign='left',
            valign='middle',
            size_hint_y=None,
        )
        label.bind(
            width=lambda widget, width: setattr(widget, 'text_size', (width, None))
        )
        label.bind(
            texture_size=lambda widget, size: setattr(
                widget, 'height', max(dp(42), size[1] + dp(12))
            )
        )
        if key is not None:
            self.building_page['controls'][key] = label
        return label

    def button(self, text, callback, *, cache_key=None, role='outline'):
        key = self.factory_key('button', cache_key)
        if key is not None and key in self.building_page['controls']:
            button = self.building_page['controls'][key]
            button._nte_callback = callback
            button.role = role
            if button.text != text:
                button.text = text
            return button
        button = DesignButton(
            text=text,
            font_name='NTEText',
            font_size=sp(16),
            size_hint_y=None,
            height=dp(52),
            role=role,
        )
        button._nte_callback = callback

        def pressed(widget):
            widget._nte_action_touch = getattr(widget, '_nte_touch_id', None)
            if self.debug and widget._nte_action_touch is not None:
                self.debug.performance.feedback(
                    'button_pressed', widget._nte_action_touch
                )

        def released(widget):
            touch = getattr(widget, '_nte_action_touch', None)
            widget._nte_action_touch = None
            try:
                widget._nte_callback()
            finally:
                if self.debug and touch is not None:
                    self.debug.performance.action_response(touch)

        button.bind(on_press=pressed, on_release=released)
        if key is not None:
            self.building_page['controls'][key] = button
        return button

    @timed('selector_setup')
    def spinner(self, label, choices, current, callback):
        self.body.add_widget(self.label(label))
        mapping = {}
        for value, name in choices:
            unique = name
            index = 2
            while unique in mapping:
                unique = name + ' (' + str(index) + ')'
                index += 1
            mapping[unique] = value
        displayed = next(
            (name for name, value in mapping.items() if value == current), T.NO_CHOICE
        )
        # A bounded, opaque modal for EVERY selector: no nested dropdown
        # escaping behind the Android navigation bar or outer ScrollView.
        entries = sorted(
            mapping.items(), key=lambda pair: (pair[1] is not None, pair[0].casefold())
        )
        self.selector_specs[label] = (entries, current)
        shown = displayed.split('\n', 1)[0]
        secondary = ''
        if label in (T.UI['character'], T.UI['ark']) and current is not None:
            from .game_names import name_pair, hierarchy_markup

            pair = name_pair(
                'CHARACTER' if label == T.UI['character'] else 'ARK',
                current,
                shown,
                catalog=self.vm.catalog,
            )
            secondary = pair['secondary']
            if secondary:
                shown = hierarchy_markup(pair['primary'] + '\n' + secondary, sp(12))
        widget = self.button(
            shown,
            lambda: self.open_selector(label, entries, callback),
            cache_key='selector:' + label,
        )
        widget._nte_name_hierarchy = bool(secondary)
        widget.markup = bool(secondary)
        if not getattr(widget, '_nte_name_bindings', False):
            widget.bind(
                width=lambda w, width: (
                    setattr(w, 'text_size', (max(dp(1), width - dp(16)), None))
                    if w._nte_name_hierarchy
                    else None
                )
            )
            widget.bind(
                texture_size=lambda w, texture: (
                    setattr(w, 'height', max(dp(52), texture[1] + dp(16)))
                    if w._nte_name_hierarchy
                    else None
                )
            )
            widget._nte_name_bindings = True
        if secondary:
            widget.text_size = (max(dp(1), widget.width - dp(16)), None)
            widget.texture_update()
            widget.height = max(dp(52), widget.texture_size[1] + dp(16))
        else:
            widget.text_size = (None, None)
            widget.height = dp(52)
        self.selector_widgets[label] = widget
        self.body.add_widget(widget)

    @timed('selector_total', frame=True)
    def open_selector(
        self,
        title,
        entries,
        callback,
        *,
        inventory_pool=False,
        inventory_cards=None,
        inventory_filters=None,
        inventory_anchor=None,
        close_label='Abbrechen',
        summary=None,
        private=False,
        on_cancel=None,
    ):
        selector_opened = perf_counter()
        build_token = (
            self.debug.performance.start(
                'selector_build', selector=title, step=self.vm.step + 1
            )
            if self.debug
            else None
        )
        self.dismiss_keyboard()
        if self.debug:
            self.debug.journal.emit(
                'selector_open',
                selector=title,
                current=None if private else self.selector_specs[title][1],
            )
        popup = ModalView(
            size_hint=(0.96, 0.90),
            auto_dismiss=False,
            background='',
            background_color=rgba('surface'),
        )
        layout = BoxLayout(orientation='vertical', padding=dp(12), spacing=dp(8))
        with layout.canvas.before:
            Color(*rgba('surface'))
            background = Rectangle(pos=layout.pos, size=layout.size)
        layout.bind(
            pos=lambda w, v: setattr(background, 'pos', v),
            size=lambda w, v: setattr(background, 'size', v),
        )
        layout.add_widget(self.label(title + ('\n' + summary if summary else ''), 21))
        if inventory_filters:
            filters = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(4))
            for label, action, active in inventory_filters:

                def filter_action(fn=action):
                    popup.dismiss(animation=False)
                    self.active_selector = None
                    fn()

                button = self.button(
                    label, filter_action, role='primary' if active else 'outline'
                )
                button.font_size = sp(13)
                button.padding = (dp(4), dp(4))
                filters.add_widget(button)
            layout.add_widget(filters)

        def select(value):
            if self.debug:
                current = self.selector_specs[title][1]
                self.debug.journal.emit(
                    'selection',
                    selector=title,
                    old_id=None if private else current,
                    new_id=None if private else value,
                    old_name=None
                    if private
                    else next((name for name, key in entries if key == current), None),
                    new_name=None
                    if private
                    else next((name for name, key in entries if key == value), None),
                )
            popup.dismiss(animation=False)
            self.active_selector = None
            callback(value)

        selector_class = RecycledSelector
        if inventory_pool:
            from .inventory_selector import InventorySelector

            selector_class = InventorySelector
            if inventory_cards is not None:
                from functools import partial
                from .inventory_card_widgets import (
                    InventoryCardSelector,
                    measurement_cache,
                )

                selector_class = partial(
                    InventoryCardSelector,
                    cards=inventory_cards,
                    display_cache=measurement_cache(self),
                )
        # A lightweight placeholder preserves the probe interface until rows
        # exist. Heavy RecycleView/pool construction starts after a real flip.
        from .selector_shell import SelectorShell, after_first_flip

        scroll = SelectorShell(entries)
        layout.add_widget(scroll)

        def populate():
            if self.active_selector is None or self.active_selector[1] is not popup:
                return
            rows = selector_class(
                entries, self.selector_specs[title][1], select, self.debug
            )
            if inventory_anchor is not None and hasattr(rows, 'restore_anchor'):
                rows._pending_anchor = inventory_anchor
            rows.private_labels = private
            if private:
                for _, _, widget in rows.rendered_rows():
                    widget._nte_diagnostic_label = 'Konsole: Planauswahl'
            if self.debug:
                self.debug.scroll_observer.attach(rows, 'selector:' + title)
            popup.bind(on_dismiss=lambda *_: rows.close())
            layout.remove_widget(scroll)
            layout.add_widget(rows, index=1)
            self.active_selector = (title, popup, rows, cancel)
            if self.debug:
                self.debug.trace.attach_tree(rows)
                self.debug.journal.emit(
                    'selector_rows_ready',
                    selector=title,
                    count=len(entries),
                    duration_ms=round((perf_counter() - selector_opened) * 1000, 3),
                )
            inventory = getattr(self, 'inventory_menu', None)
            if inventory is not None and inventory_pool:
                inventory.selector_warmup.request(
                    layout, 'inventory_selector_rows_ready'
                )

        popup.bind(on_dismiss=lambda *_: scroll.close())

        def cancel_selection():
            if self.debug:
                current = self.selector_specs[title][1]
                self.debug.journal.emit(
                    'selection_cancel',
                    selector=title,
                    old_id=current,
                    new_id=current,
                    name=None
                    if private
                    else next((name for name, key in entries if key == current), None),
                )
            popup.dismiss(animation=False)
            self.active_selector = None
            if on_cancel is not None:
                on_cancel()

        cancel = self.button(close_label, cancel_selection)
        layout.add_widget(cancel)
        popup.add_widget(layout)
        self.active_selector = (title, popup, scroll, cancel)
        if self.debug:
            self.debug.performance.finish(build_token)
            open_token = self.debug.performance.start(
                'selector_open', selector=title, step=self.vm.step + 1
            )
            popup.bind(on_open=lambda *_: self.debug.performance.finish(open_token))
            popup.bind(
                on_dismiss=lambda *_: self.debug.performance.finish(
                    open_token, failed=True
                )
            )
        if self.debug:
            popup.bind(
                on_dismiss=lambda *_: self.debug.frame_profiler.queue_inventory(
                    self.root_box, self.vm.step + 1
                )
            )
        popup.open(animation=False)
        after_first_flip(popup, populate)
        if self.debug:
            self.debug.trace.attach_tree(popup)
            self.debug.frame_profiler.queue_inventory(popup, 'selector:' + title)

    @property
    def selector_rows(self):
        if self.active_selector is None:
            return []
        return self.active_selector[2].rendered_rows()

    def selector_probe_rows(self, rect):
        if self.active_selector is None:
            return []
        scroll = self.active_selector[2]
        rendered = {key: widget for key, _, widget in scroll.rendered_rows()}
        return [
            {
                'id': key,
                'name': name,
                'index': i,
                'view_uid': rendered[key].uid if key in rendered else None,
                'rect': rect(rendered[key]) if key in rendered else None,
            }
            for i, (name, key) in enumerate(scroll.entries)
        ]

    def dismiss_keyboard(self):
        menu = getattr(self, 'settings_menu', None)
        if menu is not None and menu.name_input is not None:
            menu.name_input.focus = False
        for widgets in (self.inputs, self.load_fields):
            for widget in widgets.values():
                widget.focus = False
        if self.keyboard_session:
            self.keyboard_session.close()
        if self.keyboard_viewport:
            self.keyboard_viewport.reset()

    def android_back(self, window, key, *args):
        if key != 27:
            return False
        inventory = getattr(self, 'inventory_menu', None)
        if inventory is not None and inventory.console.back():
            return True
        from .back_navigation import back_action, dialog_cancel_label

        keyboard_open = bool(
            self.keyboard_session is not None
            and self.keyboard_session.active is not None
        )
        menu = getattr(self, 'settings_menu', None)
        keyboard_open = keyboard_open or bool(
            menu and menu.name_input is not None and menu.name_input.focus
        )
        selector = self.active_selector
        debug_dialog = self.active_debug
        action = back_action(
            keyboard_open, bool(selector or debug_dialog), self.vm.step
        )
        self.debug.journal.emit('android_back', action=action, step=self.vm.step + 1)
        if action == 'KEYBOARD':
            self.dismiss_keyboard()
        elif action == 'DIALOG':
            if selector:
                selector[3].dispatch('on_release')  # exact existing Abbrechen action
            else:
                cancel = dialog_cancel_label(debug_dialog[1])
                if cancel is not None:
                    # Preserve the exact existing cancel route (e.g. back to
                    # the Debug menu from an export confirmation), no action.
                    debug_dialog[1][cancel].dispatch('on_release')
                else:
                    debug_dialog[0].dismiss(animation=False)
                    self.active_debug = self.active_debug_scroll = None
        elif action == 'PREVIOUS_STEP':
            self.go_back()
        else:
            if self.exit_confirmation.press() == 'EXIT':
                self.persistence.completed_change()
                self.persistence.flush()
                self.stop()
            else:
                self.settings_menu.notice('Nochmal drücken zum Beenden')
                Clock.schedule_once(lambda _: self.settings_menu.refresh_notice(), 2)
        return True

    def observe_touch_lifetime(self, window, kind, touch):
        if not getattr(touch, 'is_touch', True):
            return False
        if kind == 'begin':
            self.active_touches.add(touch.uid)
        elif kind == 'update' and self.keyboard_viewport:
            self.keyboard_viewport.user_move()
        elif kind == 'end':
            self.active_touches.discard(touch.uid)
        return False

    def focus_scroll(self, widget, focused):
        if not focused:
            return
        if self.focus_scroll_event is not None:
            self.focus_scroll_event.cancel()

        def after_touch(dt):
            if not widget.focus or widget.parent is None:
                return
            if self.active_touches:
                self.focus_scroll_event = Clock.schedule_once(after_touch, 0.03)
                return
            # No animation: a cursor must not move under a short tap or while
            # the next text events are already arriving from the native IME.
            if KIVY_PLATFORM == 'android' and self.keyboard_viewport:
                self.keyboard_viewport.update()
            else:
                self.scroll.scroll_to(widget, padding=dp(24), animate=False)
            if self.debug:
                self.debug.journal.emit(
                    'focus_scroll_after_touch_end',
                    widget=self.debug.trace.describe(widget),
                )

        self.focus_scroll_event = Clock.schedule_once(after_touch, 0)

    def text_input(self, group, field, value):
        key = ('input', group, field)
        if self.building_page is not None and key in self.building_page['controls']:
            widget = self.building_page['controls'][key]
            self.inputs[(group, field)] = widget
            self.input_hints[(group, field)] = widget._nte_hint
            if widget.text != (value or ''):
                self.sync_widget_text(widget, value or '')
            return widget._nte_box
        widget = DesignTextInput(
            keyboard_mode='managed' if KIVY_PLATFORM == 'android' else 'auto',
            text=value or '',
            multiline=False,
            font_name='NTEText',
            font_size=sp(16),
            size_hint_y=None,
            height=dp(50),
            write_tab=False,
            # ScrollView can forward a short touch only after touch-up. Do not
            # let the global touch-up focus handler immediately close its IME.
            # Selection of another field and Done/navigation still dismiss it.
            unfocus_on_touch=False,
            input_type='number'
            if KIVY_PLATFORM == 'android' or group == 'level'
            else 'text',
        )
        widget._nte_integer_only = group == 'level'
        if self.numeric_mirror:
            self.numeric_mirror.attach(widget)
        if group != 'level':
            widget.bind(focus=finish_numeric_edit)
        widget.bind(on_text_validate=lambda field: setattr(field, 'focus', False))
        widget.bind(
            focus=lambda _, focused: (
                self.persist_completed_change() if not focused else None
            )
        )
        if self.keyboard_session:
            widget.bind(focus=self.keyboard_session.focus_changed)
        widget.bind(focus=self.focus_scroll)
        if group == 'white':
            widget.bind(text=lambda _, value: self.set_white_input(value))
        elif group == 'level':
            widget.bind(text=lambda _, value: self.set_ark_level_input(value))
        else:
            widget.bind(text=lambda _, value: self.input_changed(group, field, value))
        self.inputs[(group, field)] = widget
        box = BoxLayout(
            orientation='vertical', size_hint_y=None, height=dp(50), pos_hint={'top': 1}
        )
        hint = Label(
            text='',
            font_name='NTEText',
            font_size=sp(14),
            halign='left',
            valign='middle',
            size_hint_y=None,
            height=0,
            color=rgba('warning_text'),
        )
        hint.bind(width=lambda _, width: setattr(hint, 'text_size', (width, None)))

        def resize(*_):
            hint.height = max(dp(32), hint.texture_size[1] + dp(8)) if hint.text else 0
            box.height = dp(50) + hint.height

        def validate(_, value):
            hint.text = (
                numeric_hint(value, editing=widget.focus, group=group, field=field)
                if group != 'level'
                else ark_level_hint(value)
            )
            resize()

        hint.bind(texture_size=resize)
        widget.bind(text=validate)
        widget.bind(focus=lambda *_: validate(widget, widget.text))
        box.add_widget(widget)
        box.add_widget(hint)
        validate(widget, widget.text)
        self.input_hints[(group, field)] = hint
        widget._nte_box, widget._nte_hint = box, hint
        if self.building_page is not None:
            self.building_page['controls'][key] = widget
        return box

    def set_white_input(self, value):
        if not getattr(self, 'syncing_input_values', False):
            self.vm.white_panel_base = value

    def set_ark_level_input(self, value):
        if getattr(self, 'syncing_input_values', False):
            return
        self.vm._storage_unknown_level = False
        self.vm.ark_level = value
        self.update_ark_values()

    @staticmethod
    def resize_ark_values(label, size):
        label.height = max(dp(32), size[1] + dp(8)) if label.text else 0

    @staticmethod
    def resize_legacy_library_width(button, width):
        button.text_size = (max(dp(1), width - dp(16)), None)

    @staticmethod
    def resize_legacy_library_height(button, texture_size):
        button.height = max(dp(52), texture_size[1] + dp(16))

    def update_ark_values(self):
        from .ark_values_display import ark_values

        label = getattr(self, 'ark_values_label', None)
        if label is not None:
            label.text = ark_values(self.vm.catalog, self.vm.ark_id, self.vm.ark_level)
            label.height = (
                max(dp(32), label.texture_size[1] + dp(8)) if label.text else 0
            )
            label.opacity = 1 if label.text else 0

    def input_changed(self, group, field, value):
        if getattr(self, 'syncing_input_values', False):
            return
        self.vm.set_value(group, field, value)
        if field == 'ScalingPercentPP':
            self.update_white_visibility()

    def update_white_visibility(self):
        if self.white_box is None:
            return
        needed = self.vm.needs_white_base()
        if needed:
            self.white_box.height = max(dp(112), self.white_box.minimum_height)
            if self.white_box.parent is None:
                anchor = getattr(self, 'white_anchor', None)
                index = (
                    self.body.children.index(anchor) + 1
                    if anchor in self.body.children
                    else 0
                )
                self.body.add_widget(self.white_box, index=index)
                if self.debug:
                    self.debug.attach()
        elif self.white_box.parent is self.body:
            for key, widget in self.inputs.items():
                if key[0] == 'white':
                    widget.focus = False
            self.body.remove_widget(self.white_box)

    def screen_awake_event(self, event, **fields):
        debug = getattr(self, 'debug', None)
        if debug is not None:
            debug.screen_awake_event(event, **fields)

    def fit_header_label(self, label, size):
        from kivy.core.text import Label as CoreLabel
        from .header_fit import fit_font

        def measure(font):
            probe = CoreLabel(
                text=label.text, font_name='NTEText', font_size=font, bold=label.bold
            )
            probe.refresh()
            return probe.texture.size[0]

        label.font_size = fit_font(size[0], sp(label._nte_header_max_sp), measure)
        label.text_size = size

    def build(self):
        Window.softinput_mode = 'below_target'
        Window.clearcolor = rgba('background')
        self.root_box = BoxLayout(orientation='vertical', padding=dp(16), spacing=dp(8))
        from .debug_control import DebugControl

        from .screen_awake import android_screen_awake

        self.screen_awake = android_screen_awake(
            KIVY_PLATFORM == 'android', self.screen_awake_event
        )
        self.debug = DebugControl(self)
        from .persistence import PersistenceController
        from .settings_menu import SettingsMenu
        from .back_navigation import ExitConfirmation

        self.persistence_notice = self.label('', 13)
        self.integrity_notice = self.label('', 13)
        self.data_stamp_notice = self.button(
            'Mit älteren Daten gespeichert – antippen',
            lambda: self.settings_menu.confirm_adopt_stamp(),
        )
        self.data_stamp_notice.font_size = sp(13)
        self.data_stamp_notice.padding = (dp(4), dp(4))
        self.data_stamp_notice._nte_header_max_sp = 13
        self.data_stamp_notice.bind(
            size=lambda widget, size: self.fit_header_label(
                widget, (max(dp(1), size[0] - dp(8)), max(dp(1), size[1] - dp(8)))
            )
        )

        self.integrity_notice.color = rgba('warning_text')
        self.settings_menu = SettingsMenu(self)
        self.persistence = PersistenceController(
            self.user_data_dir,
            self.vm,
            self.debug.metadata.get('app_version', '0.29.0 2C-1'),
            Clock,
            self.warmup_busy,
            self.debug.journal.emit,
            self.settings_menu.notice,
        )
        from .inventory_menu import InventoryMenu

        self.inventory_menu = InventoryMenu(self)
        self.inventory_buttons = {}
        self.exit_confirmation = ExitConfirmation()
        if KIVY_PLATFORM == 'android':
            self.screen_awake.request(self.persistence.store.keep_screen_on)
            from .game_names import select_language

            try:
                select_language(self.persistence.store.game_names_language)
            except ValueError:
                pass  # Default German falls back to existing English names.

        for notice in self.persistence.status():
            self.debug.journal.emit('storage_startup_notice', message=notice)
        from .load_mode import LoadMode

        self.load_mode = LoadMode(self.debug.metadata)
        self.debug.journal.emit('frame_policy', **FRAME_POLICY)
        if KIVY_PLATFORM == 'android':
            from .frame_policy import request_android_mode

            request_android_mode(self.debug.journal.emit)
        if KIVY_PLATFORM == 'android':
            from .keyboard_session import KeyboardSession
            from .numeric_keyboard import android_keyboard

            from .native_numeric_mirror import android_numeric_mirror

            self.numeric_mirror = android_numeric_mirror(Clock, self.debug.journal.emit)
            self.numeric_keyboard = android_keyboard(self.debug.journal.emit)
            self.keyboard_session = KeyboardSession(
                Window, Clock, self.debug.journal.emit, self.numeric_keyboard.configure
            )
        Window.bind(on_motion=self.observe_touch_lifetime)
        if KIVY_PLATFORM == 'android':
            from .native_touch_cancel import install_android_touch_cancel

            self.native_touch_cancel = install_android_touch_cancel(self)
        if KIVY_PLATFORM == 'android':
            # on_key_down precedes ModalView.on_keyboard and Android's default
            # moveTaskToBack. Return False only at the first page with no layer.
            Window.bind(on_key_down=self.android_back)
        header = BoxLayout(spacing=dp(12), size_hint_y=None, height=dp(64))
        kiwi = Image(
            source=str(
                files('nte_gear_optimizer_app').joinpath(
                    'assets/icons/kiwi_slice_transparent_512.png'
                )
            ),
            size_hint=(None, None),
            size=(dp(48), dp(48)),
            pos_hint={'center_y': 0.5},
        )
        header.add_widget(kiwi)
        titles = BoxLayout(
            orientation='vertical',
            size_hint_y=None,
            height=dp(52),
            pos_hint={'center_y': 0.5},
        )
        # Header labels have fixed line boxes; the ordinary paragraph-label
        # texture-height binding must not expand these two rows independently.
        title = Label(
            text=T.TITLE,
            font_name='NTEText',
            font_size=sp(22),
            bold=True,
            color=rgba('text'),
            size_hint_y=None,
            height=dp(30),
            halign='left',
            valign='middle',
            shorten=False,
            shorten_from='right',
        )
        subtitle = Label(
            text='inoffiziell · in Entwicklung',
            font_name='NTEText',
            font_size=sp(14),
            color=rgba('muted'),
            size_hint_y=None,
            height=dp(22),
            halign='left',
            valign='middle',
            shorten=False,
        )
        for label in (title, subtitle):
            label.bind(size=self.fit_header_label)
            label._nte_header_max_sp = 22 if label is title else 14
            titles.add_widget(label)
        header.add_widget(titles)
        self.settings_button = self.button('⚙', self.settings_menu.menu)
        self.settings_button.size_hint = (None, None)
        self.settings_button.size = (dp(52), dp(52))
        self.settings_button.pos_hint = {'center_y': 0.5}
        self.settings_button._nte_accessibility_label = 'Einstellungen'
        header.add_widget(self.settings_button)
        self.header_widgets = {
            'header': header,
            'kiwi': kiwi,
            'titles': titles,
            'title': title,
            'subtitle': subtitle,
        }
        self.root_box.add_widget(header)
        self.root_box.add_widget(self.data_stamp_notice)
        self.root_box.add_widget(self.integrity_notice)
        self.root_box.add_widget(self.persistence_notice)
        self.settings_menu.refresh_notice()
        self.segments = StepSegments()
        self.root_box.add_widget(self.segments)
        self.progress = self.label('', 17, bold=True)
        self.root_box.add_widget(self.progress)
        self.scroll = ResponsiveScrollView(do_scroll_x=False)
        self.body = BoxLayout(orientation='vertical', spacing=dp(10), size_hint_y=None)
        self.body.bind(minimum_height=self.body.setter('height'))
        self.scroll.add_widget(self.body)
        self.root_box.add_widget(self.scroll)
        footer = BoxLayout(spacing=dp(12), size_hint_y=None, height=dp(54))
        self.back_button = self.button(T.BACK, self.go_back)
        self.next_button = self.button(T.NEXT, self.go_next, role='primary')
        for button in (self.back_button, self.next_button):
            button.font_size = sp(14)
            button.padding = (dp(8), dp(4))
            button.bind(
                width=lambda widget, width: setattr(
                    widget, 'text_size', (max(dp(1), width - dp(16)), None)
                )
            )

        footer.add_widget(self.back_button)
        footer.add_widget(self.next_button)
        self.root_box.add_widget(footer)
        self.root_box.add_widget(
            self.label(
                T.footer(
                    os.environ.get('NTE_TEST_MODE') == 'smoke',
                    os.environ.get('NTE_FONT_PROBE') == '1',
                ),
                14,
            )
        )
        self.debug_button = self.button('Debug', self.debug.menu, role='text')
        self.debug_button.height = dp(48)
        self.root_box.add_widget(self.debug_button)
        self.render()
        if KIVY_PLATFORM == 'android':
            from .minimal_keyboard_viewport import (
                MinimalKeyboardViewport,
                android_geometry_reader,
            )

            self.keyboard_viewport = MinimalKeyboardViewport(
                self,
                Window,
                Clock,
                android_geometry_reader(),
                self.debug.journal.emit,
                gap=dp(8),
            )
        from .settings_accessibility import install as install_settings_accessibility

        self.settings_accessibility = install_settings_accessibility(
            self, Window, Clock, KIVY_PLATFORM
        )
        return self.root_box

    def persist_completed_change(self):
        if self.persistence is not None:
            self.persistence.completed_change()

    def go_back(self):
        self.dismiss_keyboard()
        before = self.vm.step
        self.vm.back()
        if self.debug:
            self.debug.journal.flush_inputs(force=True)
            self.debug.journal.emit(
                'step', action='back', before=before, after=self.vm.step
            )
        self.render()
        self.persist_completed_change()

    def go_next(self):
        self.dismiss_keyboard()
        before = self.vm.step
        self.vm.next()
        if self.debug:
            self.debug.journal.flush_inputs(force=True)
            self.debug.journal.emit(
                'step', action='next', before=before, after=self.vm.step
            )
        if self.vm.step == 3:
            self.vm.calculate()
            if self.debug:
                self.debug.result()
        self.render()
        self.persist_completed_change()

    def change(self, method, value):
        self.dismiss_keyboard()
        method(value)
        self.render()
        self.persist_completed_change()

    def profile_change(self, key, value):
        self.dismiss_keyboard()
        self.vm.set_override(key, value)
        self.render()
        self.persist_completed_change()

    PAGE_FIELDS = (
        'inputs',
        'input_hints',
        'decimal_buttons',
        'load_fields',
        'load_commas',
        'white_box',
        'white_anchor',
        'zero_buttons',
        'selector_specs',
        'selector_widgets',
        'jump_buttons',
    )

    def page_key(self):
        if self.vm.step in (1, 2):
            groups = tuple(
                (k, tuple(v)) for k, v in self.vm.groups(self.vm.step == 2).items()
            )
            return (
                self.vm.step,
                groups,
                self.vm.profile().get('ScalingStat'),
                self.load_mode.enabled,
            )
        return (self.vm.step,)

    def page_signature(self):
        if self.vm.step == 0:
            return (
                self.vm.character_id,
                getattr(self, 'show_all_arks', False),
                self.vm.ark_id,
                self.vm.profile_id,
                self.vm.branch_id,
                tuple(sorted(self.vm.overrides.items())),
                name_signature(self.vm.catalog),
            )
        if self.vm.step == 3:
            return (
                id(self.vm.last_result),
                self.details_expanded,
                self.clarification_expanded,
                self.show_all_values,
                name_signature(self.vm.catalog),
            )
        return self.page_key()

    def sync_widget_text(self, widget, value):
        previous = getattr(self, 'syncing_input_values', False)
        self.syncing_input_values = True
        try:
            widget.text = value
        finally:
            self.syncing_input_values = previous

    def sync_input_values(self, fields=None):
        groups = {
            'current': self.vm.current,
            'x': self.vm.item_x,
            'y': self.vm.item_y,
            'level': {'ArkLevel': self.vm.ark_level},
            'white': {'WhitePanelBase': self.vm.white_panel_base},
        }
        for (group, field), widget in self.inputs.items():
            if fields is not None and (group, field) not in fields:
                continue
            value = groups[group].get(field) or ''
            if widget.text != value:
                self.sync_widget_text(widget, value)
        self.update_white_visibility()

    @timed('render', frame=True)
    @phase('canvas_build')
    def render(self):
        from .reconcile_layout import ReconcileLayout

        self.vm.performance = self.debug.performance if self.debug else None
        self.dismiss_keyboard()
        if self.active_page is not None:
            self.active_page['state'] = {
                name: getattr(self, name, None) for name in self.PAGE_FIELDS
            }
            self.active_page['scroll_y'] = self.scroll.scroll_y
        key = self.page_key()
        page = self.page_records.get(key)
        if page is None:
            body = (ReconcileLayout if self.vm.step in (0, 3) else BoxLayout)(
                orientation='vertical', spacing=dp(10), size_hint_y=None
            )
            body.bind(minimum_height=body.setter('height'))
            page = {
                'body': body,
                'controls': {},
                'state': {},
                'signature': None,
                'scroll_y': 1,
            }
            self.page_records[key] = page
            # Bound retained schema variants. Four ordinary pages always fit;
            # old profile-specific variants may be rebuilt after many changes.
            if len(self.page_records) > 10:
                victim = next(
                    k for k in self.page_records if k != key and k[0] in (1, 2)
                )
                self.page_records.pop(victim)
        if self.body is not page['body']:
            if self.body.parent is self.scroll:
                self.scroll.remove_widget(self.body)
            self.body = page['body']
            self.scroll.add_widget(self.body)
        self.active_page = page
        defaults = {
            'inputs': {},
            'input_hints': {},
            'decimal_buttons': {},
            'load_fields': {},
            'load_commas': {},
            'white_box': None,
            'white_anchor': None,
            'zero_buttons': [],
            'selector_specs': {},
            'selector_widgets': {},
            'jump_buttons': {},
        }
        for name, value in defaults.items():
            setattr(self, name, page['state'].get(name, value))
        self.progress.text = (
            'Aktuelles Teil ↔ Neues Teil'
            if self.vm.step == 2
            else T.STEPS[self.vm.step]
        )
        self.segments.step = self.vm.step
        self.back_button.disabled = self.vm.step == 0
        self.next_button.text = T.NEXT if self.vm.step < 3 else T.UI['recalculate']
        signature = self.page_signature()
        refresh = page['signature'] != signature
        if refresh:
            if self.vm.step in (0, 3):
                self.building_page = page
                self.factory_counts = {}
                self.body.begin_refresh()
                self.inputs = {}
                self.input_hints = {}
                self.decimal_buttons = {}
                self.selector_specs = {}
                self.selector_widgets = {}
                self.jump_buttons = {}
            self.populate_page()
            if self.vm.step in (0, 3):
                self.body.end_refresh()
            self.building_page = None
            page['signature'] = signature
            if self.vm.step == 3:
                page['result_reference'] = self.vm.last_result
            page['state'] = {
                name: getattr(self, name, None) for name in self.PAGE_FIELDS
            }
        self.sync_input_values()
        self.scroll.scroll_y = page['scroll_y']
        if self.debug:
            self.debug.attach()
            self.debug.journal.emit(
                'screen', step=self.vm.step, retained_page=not refresh
            )
        if self.vm.step == 3:
            self.result_warmup.request(self.body)
        else:
            self.result_warmup.cancel('NOT_RESULT_PAGE')

    def populate_page(self):
        if self.vm.step == 0:
            self.selection()
        elif self.vm.step in (1, 2):
            self.values_screen(parts=self.vm.step == 2)
        else:
            self.result_screen()

    def result_card(self, key):
        cache = self.factory_key('card', key)
        card = self.building_page['controls'].get(cache)
        if card is None:
            card = ResultCard()
            self.building_page['controls'][cache] = card
        card.begin_refresh()
        self.body.add_widget(card)
        return card

    def result_screen(self):
        leading, changed, guide, hints = result_sections(
            self.vm.compact_display(), T.CHANGED, T.HINTS
        )
        engine = self.vm.last_result['engine']
        top = self.result_card('verdict')
        cache = self.factory_key('verdict_mark', 'result')
        mark = self.building_page['controls'].get(cache)
        if mark is None:
            mark = VerdictMark()
            self.building_page['controls'][cache] = mark
        mark.verdict = engine.get('Verdict') or ''
        from .reconcile_layout import ReconcileLayout

        row_key = self.factory_key('result_header', 'verdict')
        row = self.building_page['controls'].get(row_key)
        if row is None:
            row = ReconcileLayout(
                orientation='horizontal', size_hint_y=None, height=dp(48), spacing=dp(8)
            )
            self.building_page['controls'][row_key] = row
        row.begin_refresh()
        row.add_widget(mark)
        top.add_widget(row)
        head = leading.split('\n\nWas fehlt', 1)[0]
        title, _, rest = head.partition('\n')
        color = (
            'accent_text'
            if engine.get('Verdict') == 'BETTER'
            else ('warning_text' if engine.get('Verdict') == 'WORSE' else 'text')
        )
        row.add_widget(
            self.label(
                T.VERDICTS.get(engine.get('Verdict'), 'Unentscheidbar'),
                22,
                bold=True,
                color=color,
                cache_key='verdict:title',
            )
        )
        row.end_refresh()
        if rest:
            top.add_widget(self.label(rest, 14, cache_key='verdict:rest'))
        top.end_refresh()
        if engine.get('Verdict') is None:
            missing = self.result_card('missing')
            missing.add_widget(
                self.label('Was fehlt', 17, bold=True, cache_key='missing:title')
            )
            for step, messages in self.vm.missing_groups():
                missing.add_widget(
                    self.label(
                        T.STEPS[step], 17, bold=True, cache_key=f'missing:{step}:title'
                    )
                )
                button = self.button(
                    'Zu Schritt ' + str(step + 1),
                    lambda step=step: self.jump_to(step),
                    cache_key=f'missing:{step}:jump',
                )
                self.jump_buttons[step] = button
                missing.add_widget(button)
                missing.add_widget(
                    self.label(
                        '\n'.join(messages),
                        color='warning_text',
                        cache_key=f'missing:{step}:body',
                    )
                )
            missing.end_refresh()
        changes = self.result_card('changes')
        changes.add_widget(
            self.label('Was sich ändert', 17, bold=True, cache_key='changes:title')
        )
        changes.add_widget(
            self.label(
                changed.removeprefix(T.CHANGED).lstrip('\n'), cache_key='changes:body'
            )
        )
        if engine.get('Verdict') is None:
            changes.add_widget(
                self.button(
                    'Alle Werte zur Klärung'
                    if not self.clarification_expanded
                    else 'Klärungswerte einklappen',
                    self.toggle_clarification,
                    cache_key='clarification',
                )
            )
            if self.clarification_expanded:
                changes.add_widget(
                    self.label(
                        self.vm.clarification_display(), cache_key='clarification:body'
                    )
                )
        changes.end_refresh()
        from .guide_table_model import table_model
        from .guide_table_widget import GuideTable

        model = table_model(self.vm.catalog, self.vm.character_id, self.vm.profile_id)
        guide_card = self.result_card('guide')
        guide_card.add_widget(
            self.label(model['title'], 17, bold=True, cache_key='guide:title')
        )
        table_key = self.factory_key('guide_table', 'guide')
        table = self.building_page['controls'].get(table_key)
        if table is None:
            table = GuideTable()
            self.building_page['controls'][table_key] = table
        table.set_model(model)
        guide_card.add_widget(table)
        guide_card.end_refresh()
        notes = self.result_card('hints')
        notes.add_widget(self.label(T.HINTS, 17, bold=True, cache_key='hints:title'))
        notes.add_widget(self.label(hints, cache_key='hints:body'))
        notes.end_refresh()
        details = self.result_card('details')
        self.details_button = self.button(
            T.DETAILS_CLOSE if self.details_expanded else T.DETAILS_OPEN,
            self.toggle_details,
            cache_key='details:toggle',
        )
        details.add_widget(self.details_button)
        if self.details_expanded:
            self.all_values_button = self.button(
                T.SHOW_CHANGED if self.show_all_values else T.SHOW_ALL,
                self.toggle_all_values,
                cache_key='details:all',
            )
            details.add_widget(self.all_values_button)
            details.add_widget(
                self.label(
                    self.vm.details_display(self.show_all_values),
                    cache_key='details:body',
                )
            )
        details.end_refresh()

    def jump_to(self, step):
        before = self.vm.step
        self.vm.jump_to(step)
        if self.debug:
            self.debug.journal.emit('step', action='jump', before=before, after=step)
        self.render()

    def toggle_clarification(self):
        self.clarification_expanded = not self.clarification_expanded
        self.render()

    def toggle_details(self):
        self.details_expanded = not self.details_expanded
        self.render()

    def toggle_all_values(self):
        self.show_all_values = not self.show_all_values
        self.render()

    def show_reference_detail(self, text):
        self.dismiss_keyboard()
        popup = ModalView(
            size_hint=(0.96, 0.90),
            auto_dismiss=False,
            background='',
            background_color=rgba('surface'),
        )
        layout = BoxLayout(orientation='vertical', padding=dp(12), spacing=dp(8))
        scroll = ResponsiveScrollView(do_scroll_x=False)
        scroll.add_widget(self.label(text, 14))
        layout.add_widget(scroll)

        def close():
            popup.dismiss(animation=False)
            self.active_debug = None

        button = self.button('Schließen', close)
        layout.add_widget(button)
        popup.add_widget(layout)
        self.active_debug = (popup, {'Schließen': button})
        self.debug.scroll_observer.attach(scroll, 'reference:detail')
        popup.bind(
            on_dismiss=lambda *_: self.debug.frame_profiler.queue_inventory(
                self.root_box, self.vm.step + 1
            )
        )
        popup.open(animation=False)
        self.debug.trace.attach_tree(popup)
        self.debug.frame_profiler.queue_inventory(popup, 'reference:detail')

    def set_load_mode(self, enabled):
        if not self.load_mode.available:
            return
        self.load_mode.set_enabled(enabled)
        self.debug.journal.emit('test_load_mode', enabled=self.load_mode.enabled)
        self.render()

    def open_load_list(self, kind):
        if not self.load_mode.available:
            return
        entries = (
            self.load_mode.ark_rows(self.vm.catalog['Arks'])
            if kind == 'arks'
            else self.load_mode.inventory_rows()
        )
        title = (
            'Belastungstest: 300 Arks'
            if kind == 'arks'
            else 'Belastungstest: 100 Teile'
        )
        self.selector_specs[title] = (entries, self.load_mode.choice)
        self.open_selector(title, entries, self.load_mode.select)

    def load_text_input(self, key):
        # Same component shape as real inputs, but all values/hints/callbacks
        # stay in the synthetic mode. This is load, not another build input.
        widget = DesignTextInput(
            text=self.load_mode.values.get(key, ''),
            multiline=False,
            font_name='NTEText',
            font_size=sp(16),
            size_hint_y=None,
            height=dp(50),
            keyboard_mode='managed' if KIVY_PLATFORM == 'android' else 'auto',
            input_type='number' if KIVY_PLATFORM == 'android' else 'text',
            unfocus_on_touch=False,
            write_tab=False,
        )
        widget._nte_integer_only = False
        if self.numeric_mirror:
            self.numeric_mirror.attach(widget)
        widget.bind(focus=finish_numeric_edit)
        widget.bind(on_text_validate=lambda w: setattr(w, 'focus', False))
        if self.keyboard_session:
            widget.bind(focus=self.keyboard_session.focus_changed)
        widget.bind(focus=self.focus_scroll)
        widget.bind(text=lambda _, v: self.load_mode.values.__setitem__(key, v))
        box = BoxLayout(
            orientation='vertical', size_hint_y=None, height=dp(50), pos_hint={'top': 1}
        )
        hint = Label(
            text='',
            font_name='NTEText',
            font_size=sp(14),
            halign='left',
            valign='middle',
            size_hint_y=None,
            height=0,
            color=rgba('warning_text'),
        )
        hint.bind(width=lambda w, v: setattr(w, 'text_size', (v, None)))

        def resize(*_):
            hint.height = max(dp(32), hint.texture_size[1] + dp(8)) if hint.text else 0
            box.height = dp(50) + hint.height

        def validate(_, value):
            hint.text = numeric_hint(value, editing=widget.focus)
            resize()

        hint.bind(texture_size=resize)
        widget.bind(text=validate)
        widget.bind(focus=lambda *_: validate(widget, widget.text))
        box.add_widget(widget)
        box.add_widget(hint)
        widget._nte_hint = hint
        validate(widget, widget.text)
        self.load_fields[key] = widget
        return box

    def load_fields_screen(self):
        if not self.load_mode.enabled:
            return
        self.body.add_widget(
            self.label(
                'Nur Belastungstest: zwei zusätzliche Feldgruppen, ohne Wirkung auf das Ergebnis.',
                14,
            )
        )
        for copy in range(2):
            for group, fields in self.vm.groups(parts=True).items():
                self.body.add_widget(
                    self.label(
                        'Testgruppe ' + str(copy + 1) + ' · ' + T.GROUP_NAMES[group],
                        17,
                        bold=True,
                    )
                )
                for field in fields:
                    self.body.add_widget(
                        self.label(
                            T.field_label(
                                field, self.vm.profile().get('ScalingStat'), True
                            )
                        )
                    )
                    row = BoxLayout(spacing=dp(8), size_hint_y=None, height=dp(52))
                    for side in ('before', 'after'):
                        key = (copy, side, field)
                        row.add_widget(self.load_text_input(key))
                    row.bind(
                        minimum_height=lambda w, v: setattr(w, 'height', max(dp(52), v))
                    )
                    self.body.add_widget(row)

    def open_legacy_library(self):
        from .reference_view import reference_sections, NOTICE

        reference = self.vm.catalog.get('LegacyReference')
        if reference is None:
            return
        sections = reference_sections(reference)

        def open_section(title, records):
            entries = [(name, key) for key, name, _ in records]
            details = {key: detail for key, _, detail in records}
            self.selector_specs[title] = (entries, None)
            self.open_selector(
                title, entries, lambda key: self.show_reference_detail(details[key])
            )

        self.debug.popup(
            NOTICE,
            [
                (title, lambda title=title, rows=rows: open_section(title, rows))
                for _, title, rows in sections
            ]
            + [('Schließen', lambda: None)],
        )

    def toggle_ark_filter(self):
        self.show_all_arks = not self.show_all_arks
        self.render()

    def selection(self):
        self.spinner(
            T.UI['character'],
            [(None, T.NO_CHOICE)]
            + [
                (
                    r['CharacterID'],
                    display_name(
                        'CHARACTER',
                        r['CharacterID'],
                        r['CharacterName'],
                        catalog=self.vm.catalog,
                    ),
                )
                for r in self.vm.catalog['Characters']
            ],
            self.vm.character_id,
            lambda value: self.change(self.vm.choose_character, value),
        )
        arks, self.ark_filter_status = filter_arks(
            self.vm.catalog['Arks'],
            self.vm.character_id,
            self.character_ark_type_mappings,
            show_all=self.show_all_arks,
            character_name=next(
                (
                    r['CharacterName']
                    for r in self.vm.catalog['Characters']
                    if r['CharacterID'] == self.vm.character_id
                ),
                None,
            ),
        )
        from .ark_types import character_type, selection_warning

        expected = character_type(
            self.vm.character_id,
            self.character_ark_type_mappings,
            next(
                (
                    r['CharacterName']
                    for r in self.vm.catalog['Characters']
                    if r['CharacterID'] == self.vm.character_id
                ),
                None,
            ),
        )
        self.ark_filter_button = None
        if expected:
            self.body.add_widget(
                self.label(
                    'Alle Arks' if self.show_all_arks else 'gefiltert: Typ ' + expected,
                    14,
                )
            )
            self.ark_filter_button = self.button(
                'Nur passenden Typ anzeigen'
                if self.show_all_arks
                else 'Alle Arks anzeigen',
                self.toggle_ark_filter,
                cache_key='ark:filter_override',
            )
            self.body.add_widget(self.ark_filter_button)
        mismatch = selection_warning(self.vm.catalog['Arks'], self.vm.ark_id, expected)
        if mismatch:
            self.body.add_widget(self.label(mismatch, 14, color='warning_text'))
            if not any(r['ArkID'] == self.vm.ark_id for r in arks):
                arks = list(arks) + [
                    r for r in self.vm.catalog['Arks'] if r['ArkID'] == self.vm.ark_id
                ]
        warning = self.vm.catalog.get('LegacyReferenceWarning')
        if warning:
            self.body.add_widget(self.label(warning, 14, color='warning_text'))
        self.spinner(
            T.UI['ark'],
            [(None, T.NO_CHOICE)] + [(r['ArkID'], ark_display_name(r)) for r in arks],
            self.vm.ark_id,
            lambda value: self.change(self.vm.choose_ark, value),
        )
        from .ark_values_display import ark_values

        self.ark_values_label = self.label(
            ark_values(self.vm.catalog, self.vm.ark_id, self.vm.ark_level),
            14,
            cache_key='selection:ark_values',
        )
        self.body.add_widget(self.ark_values_label)
        if not getattr(self.ark_values_label, '_nte_ark_values_bound', False):
            self.ark_values_label.bind(texture_size=self.resize_ark_values)
            self.ark_values_label._nte_ark_values_bound = True
        self.update_ark_values()
        if self.vm.catalog.get('LegacyReference') is not None:
            legacy_button = self.button(
                'Alte Daten ansehen (ungeprüft)',
                self.open_legacy_library,
                cache_key='legacy:library',
            )
            if not getattr(legacy_button, '_nte_legacy_wrapped', False):
                legacy_button.bind(
                    width=self.resize_legacy_library_width,
                    texture_size=self.resize_legacy_library_height,
                )
                legacy_button._nte_legacy_wrapped = True
            self.resize_legacy_library_width(legacy_button, legacy_button.width)
            legacy_button.texture_update()
            self.resize_legacy_library_height(legacy_button, legacy_button.texture_size)
            self.body.add_widget(legacy_button)
        self.body.add_widget(self.label(T.UI['ark_level']))
        self.body.add_widget(self.text_input('level', 'ArkLevel', self.vm.ark_level))
        self.spinner(
            T.UI['profile'],
            [(None, T.MANUAL)]
            + [
                (
                    r['BuildProfileID'],
                    r['Name'],
                )
                for r in self.vm.profiles()
            ],
            self.vm.profile_id,
            lambda value: self.change(self.vm.choose_profile, value),
        )
        if self.vm.branches():
            options = [(None, T.ALL_BRANCHES)] + [
                (
                    r['ComparisonBranchID'],
                    r.get('ScalingMechanismName', '').replace('_', ' ').title()
                    + ' · '
                    + T.TYPE_NAMES.get(r.get('ProfileType'), T.MESSAGES['unknown']),
                )
                for r in self.vm.branches()
            ]
            self.spinner(
                T.UI['branch'],
                options,
                self.vm.branch_id,
                lambda value: self.change(self.vm.choose_branch, value),
            )
        selected = next(
            (
                r
                for r in self.vm.branches()
                if r['ComparisonBranchID'] == self.vm.branch_id
            ),
            None,
        )
        if selected:
            self.body.add_widget(self.label(T.MESSAGES['source_old']))
            if selected.get('Condition'):
                self.body.add_widget(
                    self.label(T.MESSAGES['source_condition'] + selected['Condition'])
                )
        self.body.add_widget(self.label(T.ASSUMPTION))
        profile = self.vm.profile()
        # All-branch evaluation keeps each branch's released flags independent.
        if self.vm.branches() and self.vm.branch_id is None:
            self.body.add_widget(self.label(T.UI['all_branch_note']))
        else:
            self.spinner(
                T.UI['type'],
                list(T.TYPE_NAMES.items()),
                profile.get('ProfileType'),
                lambda value: self.profile_change('ProfileType', value),
            )
            self.spinner(
                T.UI['scale'],
                list(T.SCALE_NAMES.items()),
                profile.get('ScalingStat'),
                lambda value: self.profile_change('ScalingStat', value),
            )
            if profile.get('ProfileType') == 'DAMAGE':
                self.spinner(
                    T.UI['crit'],
                    list(T.BOOL_NAMES.items()),
                    profile.get('CritEligible'),
                    lambda value: self.profile_change('CritEligible', value),
                )
                self.spinner(
                    T.UI['break'],
                    list(T.BOOL_NAMES.items()),
                    profile.get('BreakEligible'),
                    lambda value: self.profile_change('BreakEligible', value),
                )
                self.spinner(
                    T.UI['cycle'],
                    list(T.CYCLE_NAMES.items()),
                    profile.get('CycleType'),
                    lambda value: self.profile_change('CycleType', value),
                )
        self.body.add_widget(self.label(T.ARK_WARNING))

    @timed('zero', frame=True)
    def zero(self, name, parts):
        if self.numeric_mirror and self.numeric_mirror.active is not None:
            self.numeric_mirror.flush(self.numeric_mirror.active)
        self.vm.zero_group(name, parts)
        targets = ('x', 'y') if parts else ('current',)
        fields = {
            (group, field) for group in targets for field in self.vm.groups(parts)[name]
        }
        self.sync_input_values(fields)
        if self.debug:
            self.debug.journal.emit('zero_bonus', group=name, parts=parts)
        self.persist_completed_change()

    def values_screen(self, parts=False):
        self.body.add_widget(self.label(T.SWAP_NOTE if parts else T.CURRENT_NOTE))
        if parts:
            row = BoxLayout(spacing=dp(8), size_hint_y=None, height=dp(58))
            for slot, label in [
                ('x', 'Aktuelles Teil\n– aus Inventar'),
                ('y', 'Neues Teil\n– aus Inventar'),
            ]:
                button = self.button(
                    label,
                    lambda slot=slot: self.inventory_menu.choose_for_slot(slot),
                    cache_key='inventory:' + slot,
                )
                self.inventory_buttons[slot] = button
                row.add_widget(button)
            self.body.add_widget(row)
        for name, fields in self.vm.groups(parts).items():
            self.body.add_widget(self.label(T.GROUP_NAMES[name], 17, bold=True))
            if parts or name != 'scale':
                zero = self.button(
                    T.ZERO, lambda name=name: self.zero(name, parts), role='pill'
                )
                self.zero_buttons.append(zero)
                self.body.add_widget(zero)
            if parts:
                self.body.add_widget(
                    self.label(T.PART_X + '                         ' + T.PART_Y)
                )
            for field in fields:
                self.body.add_widget(
                    self.label(
                        T.field_label(
                            field, self.vm.profile().get('ScalingStat'), parts
                        )
                    )
                )
                row = BoxLayout(spacing=dp(8), size_hint_y=None, height=dp(52))
                row.bind(
                    minimum_height=lambda row, height: setattr(
                        row, 'height', max(dp(52), height)
                    )
                )
                if parts:
                    row.add_widget(
                        self.text_input('x', field, self.vm.item_x.get(field))
                    )
                    row.add_widget(
                        self.text_input('y', field, self.vm.item_y.get(field))
                    )
                else:
                    row.add_widget(
                        self.text_input('current', field, self.vm.current.get(field))
                    )
                self.body.add_widget(row)
        if parts and 'ScaleDirect' in self.vm.fields():
            self.white_box = BoxLayout(orientation='vertical', size_hint_y=None)
            self.white_box.bind(
                minimum_height=lambda *_: self.update_white_visibility()
            )
            self.white_box.add_widget(self.label(T.FIELD_LABELS['WhitePanelBase']))
            self.white_box.add_widget(
                self.text_input('white', 'WhitePanelBase', self.vm.white_panel_base)
            )
        if not self.vm.fields():
            self.body.add_widget(self.label(T.UI['missing_profile']))
        if parts:
            self.white_anchor = self.label(T.UI['parts_hint'])
            self.body.add_widget(self.white_anchor)
            self.update_white_visibility()
            self.load_fields_screen()

    def on_pause(self):
        self.result_warmup.cancel('BACKGROUND')
        self.inventory_menu.suspend()
        self.dismiss_keyboard()
        self.active_touches.clear()
        if self.persistence is not None:
            self.persistence.completed_change()
            self.persistence.flush()
        self.screen_awake.pause()
        if self.debug:
            self.debug.journal.flush_inputs(force=True)
            self.debug.journal.emit('app_pause')
            if getattr(self.debug, 'variants', None) is not None:
                self.debug.variants.suspend()
        return True

    def on_resume(self):
        self.screen_awake.resume()
        self.inventory_menu.resume()
        if self.debug:
            self.debug.journal.emit('app_resume')
            self.debug.refresh_state_labels()
            if getattr(self.debug, 'variants', None) is not None:
                self.debug.variants.resume()
        if self.vm.step == 3:
            self.result_warmup.request(self.body, 'resume')

    def on_stop(self):
        self.result_warmup.cancel('STOPPED')
        self.inventory_menu.suspend()
        observer = getattr(self.inventory_menu.console, 'output_observer', None)
        if observer is not None:
            observer.close()
        accessibility = getattr(self, 'settings_accessibility', None)
        if accessibility and accessibility.get('close'):
            accessibility['close']()
        if self.persistence is not None:
            self.persistence.completed_change()
            self.persistence.stop()
        if self.keyboard_viewport:
            self.keyboard_viewport.stop()
        self.dismiss_keyboard()
        if self.numeric_mirror:
            self.numeric_mirror.stop()
        self.screen_awake.pause()
        if self.debug:
            if KIVY_PLATFORM == 'android':
                Window.unbind(on_key_down=self.android_back)
            self.debug.stop()

    def on_start(self):
        from kivy.utils import platform

        if self.persistence.store.current and self.persistence.store.current.get(
            'inventory_refs'
        ):
            # Saved comparison inputs are independently available. Reference
            # inventory I/O must not compete with the first interactive frame.
            def after_first_frame(*_):
                Window.unbind(on_flip=after_first_frame)

                def load_references(dt):
                    if (
                        self.inventory_menu.store is None
                        and not self.inventory_menu.loading
                    ):
                        self.inventory_menu.ensure(
                            self.settings_menu.refresh_integrity_notice
                        )

                Clock.schedule_once(load_references, 0)

            Window.bind(on_flip=after_first_frame)

        if platform == 'android':
            from .android_ci import install_probe

            install_probe(self)
        if os.environ.get('NTE_TEST_MODE') == 'smoke':
            Clock.schedule_once(self.smoke, 0.8)

    def smoke(self, _dt):
        out = Path(os.environ['NTE_TEST_OUTPUT'])
        out.mkdir(parents=True, exist_ok=True)
        if self.smoke_index == 0:
            if KIVY_PLATFORM == 'win':
                assert (
                    self.settings_accessibility['status']
                    == 'REGISTERED_WINDOWS_UIA_TARGET'
                ), self.settings_accessibility
            self.vm.choose_character('ELYMS')
            self.vm.choose_ark('ARK_ECHOES_ON_HOLD')
            self.vm.ark_level = '80'
            for key, value in {
                'ProfileType': 'DAMAGE',
                'ScalingStat': 'ANG',
                'CritEligible': 'FALSE',
                'BreakEligible': 'FALSE',
                'CycleType': 'NONE',
            }.items():
                self.vm.set_override(key, value)
            self.render()
        elif self.smoke_index == 1:
            for button in list(self.zero_buttons):
                button.dispatch('on_release')
            self.inputs[('current', 'ScaleDirect')].text = '100'
        elif self.smoke_index == 2:
            for button in list(self.zero_buttons):
                button.dispatch('on_release')
            self.inputs[('x', 'ScaleDirect')].text = '10'
            self.inputs[('y', 'ScaleDirect')].text = '20'
        elif self.smoke_index == 3:
            result = self.vm.last_result
            assert (
                result['engine']['Verdict'] == 'BETTER'
                and result['engine']['VerdictRatio'] == '1.100000000'
            ), result
            assert result['engine']['Deltas']['ScaleDirect'] == '10'
            report = {
                'result': result,
                'display': self.vm.display(),
                'python': __import__('sys').version,
                'frozen': bool(getattr(__import__('sys'), 'frozen', False)),
                'kivy': __import__('kivy').__version__,
            }
            with (out / 'smoke_result.json').open(
                'x', encoding='utf-8', newline='\n'
            ) as f:
                json.dump(report, f, ensure_ascii=False, indent=2)
        Clock.schedule_once(lambda dt: self.capture_and_advance(out), 0.7)

    def capture_view(self, out, name):
        if __import__('sys').platform == 'win32':
            # ANGLE's default-framebuffer readback can be black after swap.
            # Capture the actual isolated CI window, not an invented rendering.
            import ctypes
            from ctypes import wintypes
            from PIL import ImageGrab

            find = ctypes.windll.user32.FindWindowW
            find.restype = wintypes.HWND
            find.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
            handle = find(None, self.title)
            assert handle, 'CI application window not found'
            ImageGrab.grab(window=handle).save(out / (name + '.png'))
            self.root_box.export_to_png(str(out / ('canvas_' + name + '.png')))
        else:
            Window.screenshot(name=str(out / (name + '.png')))

    def capture_and_advance(self, out):
        self.capture_view(out, 'step_' + str(self.smoke_index + 1))
        if self.smoke_index == 3:
            assert not self.details_expanded
            self.details_button.dispatch('on_release')
            assert self.details_expanded and not self.show_all_values
            Clock.schedule_once(lambda dt: self.capture_details(out), 0.7)
            return
        self.next_button.trigger_action(duration=0)
        self.smoke_index += 1
        Clock.schedule_once(self.smoke, 0.7)

    def capture_details(self, out):
        self.capture_view(out, 'details_expanded')
        self.all_values_button.dispatch('on_release')
        assert self.show_all_values
        self.details_button.dispatch('on_release')
        assert not self.details_expanded
        self.vm.step = 1
        self.render()
        self.inputs[('current', 'ScaleDirect')].text = '2.560'
        assert '2,56' in self.input_hints[('current', 'ScaleDirect')].text
        assert self.vm.calculate()['engine']['Verdict'] == 'BETTER'
        field = self.inputs[('current', 'ScaleDirect')]
        finish_numeric_edit(field, False)
        assert field.text == '2,56'
        field.text = '1.2.3'
        assert self.input_hints[('current', 'ScaleDirect')].text == T.SEPARATOR_HINT
        result = self.vm.calculate()
        assert (
            result['engine']['Verdict'] is None
            and result['part_deltas']['ScaleDirect'] == '10'
        )
        assert T.SEPARATOR_HINT in self.vm.compact_display()
        Clock.schedule_once(lambda dt: self.capture_input_help(out), 0.7)

    def capture_input_help(self, out):
        self.capture_view(out, 'input_help')
        self.vm.set_value('current', 'ScaleDirect', '100')
        self.vm.set_value('current', 'CritRatePP', '1.2.3')
        assert self.vm.calculate()['engine']['Verdict'] == 'BETTER'
        report = {
            'details_toggle': 'PASS',
            'show_all_toggle': 'PASS',
            'decimal_dot_visible_commit': 'PASS',
            'multiple_separator_field_hint': 'PASS',
            'known_delta_retained': 'PASS',
            'irrelevant_field_not_global_gate': 'PASS',
            'normal_font_probe_hidden': T.footer(False, True) == T.SESSION,
        }
        with (out / 'followup_checks.json').open(
            'x', encoding='utf-8', newline='\n'
        ) as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
        self.vm.set_value('current', 'UniversalPP', '')
        self.vm.step = 3
        self.vm.calculate()
        self.render()
        assert 'Was fehlt' in self.vm.compact_display() and 1 in self.jump_buttons
        Clock.schedule_once(lambda dt: self.capture_indeterminate(out), 0.7)

    def capture_indeterminate(self, out):
        self.capture_view(out, 'indeterminate')
        before = (dict(self.vm.current), dict(self.vm.item_x), dict(self.vm.item_y))
        decision = dict(self.vm.last_result['engine'])
        self.toggle_clarification()
        assert self.vm.last_result['engine'] == decision
        self.jump_buttons[1].dispatch('on_release')
        assert self.vm.step == 1 and before == (
            self.vm.current,
            self.vm.item_x,
            self.vm.item_y,
        )
        with (out / 'indeterminate_checks.json').open(
            'x', encoding='utf-8', newline='\n'
        ) as stream:
            json.dump(
                {
                    'missing_first': True,
                    'jump_correct': True,
                    'values_preserved': True,
                    'toggle_no_verdict_change': True,
                },
                stream,
            )
        self.stop()


def run():
    ComparisonApp().run()
