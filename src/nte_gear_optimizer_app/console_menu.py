"""Console editor: user places inventory modules, never recommends gear."""

from .game_names import display_name
from copy import deepcopy
from time import perf_counter
import uuid
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.modalview import ModalView
from . import console_plans as C
from .console_widgets import (
    ConsoleBoard,
    ConsoleTouchRoot,
    ConsoleModuleList,
    ShapeGlyph,
)
from .design_tokens import rgba
from .console_viewport import ConsoleViewport, board_extent
from .design_widgets import DesignTextInput
from .inventory_codec import fact_value
from .inventory_fields import display_choice
from .inventory_canonical import display_number


def unit_label(unit):
    # Presentation only; stored IDs and Decimal values remain unchanged.
    return {'FLAT': 'fest', 'PERCENT_POINTS': '%'}.get(unit, 'Einheit unbekannt')


class ConsoleMenu:
    def __init__(self, inventory):
        self.inventory = inventory
        self.app = inventory.app
        self.store = None
        self.plan = None
        self.popup = self.root = self.board = self.selector = None
        self._cached_popup = None
        self.selected = None
        self.row_by_id = {}
        self.shape_filter = self.type_filter = None
        self._reset_selector_top = False
        self.notice = ''
        self._summary = None
        self.last_drag_profile = None
        from .console_presentation import ConsolePresentation

        self.presentation = ConsolePresentation(
            self.app.vm.catalog, card_index=self.inventory.card_index
        )
        self.list_scroll_y = 1
        from kivy.core.window import Window
        from .output_state_observer import OutputStateObserver

        self.output_observer = OutputStateObserver(Window, self.emit)
        profiler = self.app.debug.frame_profiler
        original_active = profiler.active
        profiler.active = lambda: (
            original_active() or bool(self.popup and self.root and self.root.drag)
        )

    def snapshot(self, rect):
        if not self.popup:
            return None
        return {
            'board': rect(self.board),
            'config': rect(self.config_button),
            'plan_actions': rect(self.plan_button),
            'footer': rect(self.footer),
            'list': rect(self.selector),
            'plan': deepcopy(self.plan),
            'selected': self.selected,
            'dragging': bool(self.root.drag),
            'notice': self.notice,
            'rows': [
                {'id': i, 'name': n, 'rect': rect(w)}
                for i, n, w in self.selector.rendered_rows()
            ],
            'pool_stats': dict(self.selector.pool_stats),
            'last_drag_profile': self.last_drag_profile,
            'summary': self._summary,
        }

    def emit(self, event, **fields):
        # Never pass piece IDs/names/stat values to console diagnostics.
        self.inventory.p.emit(event, **fields)

    def shape(self, record):
        return fact_value(record.get('native_shape_id'))

    def record(self, identifier):
        action = getattr(self, '_action_snapshot', None)
        if action is not None and action.records is self.inventory.store.records:
            record = action.all_records.get(identifier)
            return (
                record
                if record is not None
                and record['record_type'] == 'MODULE'
                and identifier not in self.inventory.store.archived
                else None
            )
        return next(
            (
                r
                for r in self.inventory.store.records
                if r['id'] == identifier
                and r['id'] not in self.inventory.store.archived
                and r['record_type'] == 'MODULE'
            ),
            None,
        )

    def enter(self):
        if self.store is not None:
            self.open_current()
            return

        def loaded(store):
            self.store = store
            self.open_current()
            if store.notices:
                self.notice = 'Planhinweise vorhanden'
                self.refresh()

        self.inventory.p.submit(
            lambda: C.ConsolePlanStore(self.app.user_data_dir).load(), loaded
        )

    def open_current(self):
        self.selected = None
        self.notice = ''
        current = next(
            (p for p in self.store.plans if p['id'] == self.store.current_id), None
        )
        self.plan = (
            deepcopy(current)
            if current
            else C.new_plan(
                self.app.vm.character_id
                if hasattr(self.app.vm, 'character_id')
                else None
            )
        )
        if current is None:
            self.save()
        self.show()

    def close(self):
        if self.selector is not None:
            self.list_scroll_y = self.selector.scroll_y
        if self.root:
            self.root.cancel('VIEW_CLOSED')
        if self.popup:
            self.popup.dismiss(animation=False)
            if self.app.active_debug and self.app.active_debug[0] is self.popup:
                self.app.active_debug = None
        self.popup = None

    def show(self):
        self.app.dismiss_keyboard()
        self.close()
        if self._cached_popup is not None:
            self.popup = self._cached_popup
            self.app.active_debug = (self.popup, self._back_controls)
            self.refresh()
            self.selector.scroll_y = self.list_scroll_y
            self.popup.open(animation=False)
            return
        popup = ModalView(
            size_hint=(0.98, 0.98),
            auto_dismiss=False,
            background='',
            background_color=rgba('surface'),
        )
        self.popup = popup
        root = ConsoleTouchRoot(self)
        self.root = root
        self.plan_button = self.app.button(
            self.plan['name'] + ' · Planaktionen', self.plan_actions
        )
        root.add_widget(self.plan_button)
        self.config_button = self.app.button('', self.setup)
        self.config_button.height = dp(60)
        root.add_widget(self.config_button)
        holder = BoxLayout(size_hint_y=None, height=dp(240))
        self.board = ConsoleBoard(self)
        holder.add_widget(self.board)

        content = BoxLayout(orientation='vertical', spacing=dp(8))
        content.add_widget(holder)
        root.add_widget(content)
        self.selector = ConsoleModuleList([], self.select_piece, self)
        content.add_widget(self.selector)
        self.footer = self.app.button('', self.values)
        root.add_widget(self.footer)
        viewport = ConsoleViewport(self)
        self.viewport = viewport
        root.size_hint_y = None
        viewport.add_widget(root)
        popup.add_widget(viewport)
        self._cached_popup = popup

        def resize_board(*_):
            row_extent = max(dp(100), self.selector.stride - dp(4))
            reserved = (
                root.padding[1]
                + root.padding[3]
                + root.spacing * 3
                + content.spacing
                + self.plan_button.height
                + self.config_button.height
                + self.footer.height
                + row_extent
            )
            width = max(dp(1), viewport.width - root.padding[0] - root.padding[2])
            wide = width > viewport.height and width >= dp(720)
            content.orientation = 'horizontal' if wide else 'vertical'
            if wide:
                fixed = reserved - content.spacing - row_extent
                side = max(dp(240), min(width * 0.52, viewport.height - fixed))
                root.height = max(viewport.height, fixed + max(side, row_extent))
                holder.size_hint = (None, 1)
                holder.width = side
            else:
                side, extent = board_extent(width, viewport.height, reserved, dp(240))
                root.height = extent
                holder.size_hint = (1, None)
                holder.height = side
            self.board.size = (side, side)

        self._resize_console = resize_board
        self.config_button.bind(
            texture_size=lambda w, texture: setattr(
                w, 'height', max(dp(60), texture[1] + dp(16))
            )
        )
        self.config_button.bind(height=resize_board)
        viewport.bind(size=resize_board)
        resize_board()
        self.app.active_debug = (
            popup,
            {'Zurück': self.app.button('Zurück', self.leave)},
        )
        self._back_controls = self.app.active_debug[1]
        popup.bind(on_dismiss=lambda *_: root.cancel('MODAL_DISMISSED'))
        popup.open(animation=False)
        self.app.debug.trace.attach_tree(popup)
        self.app.debug.scroll_observer.attach(self.selector, 'console_modules')
        for button in [self.plan_button, self.config_button, self.footer]:
            from kivy.metrics import sp

            button._nte_diagnostic_label = 'Konsole: Bedienfeld'
            button.font_size = sp(13)
            button.bind(
                width=lambda w, v: setattr(
                    w, 'text_size', (max(dp(1), v - dp(16)), None)
                )
            )
            button.text_size = (max(dp(1), button.width - dp(16)), None)
        saved_scroll_y = self.list_scroll_y
        self.refresh()
        self.list_scroll_y = saved_scroll_y
        self.selector.scroll_y = saved_scroll_y
        self.app.debug.frame_profiler.queue_inventory(popup, 'console_editor')

    def refresh(self):
        if not self.popup:
            return
        start = perf_counter()
        records = self.inventory.store.records
        archived = self.inventory.store.archived
        action = getattr(self, '_action_snapshot', None)
        incremental = bool(
            getattr(self, '_placement_changed', False)
            and action is not None
            and action.matches(
                self.plan, records, archived, self.shape_filter, self.type_filter
            )
        )
        self._placement_changed = False
        summary_records = (
            [
                action.all_records[placement['item_id']]
                for placement in self.plan['placements']
                if placement['item_id'] in action.all_records
            ]
            if incremental
            else records
        )
        self._summary = self.presentation.summary(
            self.plan,
            summary_records,
            archived,
            checksum_matches=self.inventory.store.checksum_matches,
        )
        ch = C.character_geometry(self.plan['character_id'])
        name = (
            display_name(
                'CHARACTER', ch['character_id'], ch['name'], catalog=self.app.vm.catalog
            )
            if ch
            else 'Charakter wählen'
        )
        proof = (
            'im Spiel bestätigt'
            if ch and ch['evidence']['EvidenceStatus'].startswith('CONFIRMED_IN_GAME')
            else 'aus Guides'
            if ch
            else 'manuell wählbar'
        )
        expected = ch['mask_id'] if ch else None
        mask = self.plan['mask_id']
        label = 'Typ ' + mask[-1] if mask else 'Typ wählen'
        if expected and expected != mask:
            proof += ' · manuell geändert'
        self.config_button.text = name + ' · ' + label + '\n' + proof
        self.plan_button.text = self.plan['name'] + ' · Planaktionen'
        self.footer.text = (
            (self.notice + ' · ' if self.notice else '')
            + str(self._summary['occupied'])
            + '/20 · Werte / Zurück'
        )
        self.footer.height = dp(48)
        self.board.redraw()
        prepared_start = perf_counter()
        changed_cards = None
        if incremental:
            entries, changed_cards = action.update(self.plan, self.selected)
            rows = action.rows
            self.row_by_id = action.rows_by_id
        else:
            rows = self.presentation.rows(
                self.plan, records, archived, self.shape_filter, self.type_filter
            )
            entries = self.presentation.entries(rows, self.selected)
            if hasattr(self.presentation, 'cached_bases'):
                from .console_action_snapshot import ConsoleActionSnapshot

                action = ConsoleActionSnapshot(
                    self.presentation,
                    rows,
                    entries,
                    self.plan,
                    records,
                    archived,
                    self.shape_filter,
                    self.type_filter,
                    self.selected,
                )
            else:
                action = (
                    None  # Optional display optimization; full rendering still works.
                )
            self._action_snapshot = action
            self.row_by_id = (
                action.rows_by_id
                if action is not None
                else {r['record']['id']: r for r in rows}
            )
        self.selector.entry_positions = (
            action.positions
            if action is not None
            else {r['record']['id']: i for i, r in enumerate(rows)}
        )
        self.selector._changed_card_ids = changed_cards
        self.app.debug.performance.record(
            'console_card_preparation',
            prepared_start,
            **self.presentation.preparation_stats,
        )
        reset_top = getattr(self, '_reset_selector_top', False)
        anchor = (
            ((entries[0][1], 0) if entries else None)
            if reset_top
            else self.selector.viewport_anchor()
        )
        self.list_scroll_y = 1 if reset_top else self.selector.scroll_y
        self.selector.entries = tuple(entries)
        self.selector.cards = self.presentation.cards
        self.selector.card_versions = self.presentation.height_keys
        self.selector._pending_anchor = anchor
        if reset_top:
            # Old rows must not expose stale IDs or coordinates while the
            # ScrollView transform still belongs to the previous content size.
            # Keep complete entries now; bind the visible pool in the normal
            # pre-frame geometry phase, after the surrounding layout settles.
            self.selector.geometry_active = True
            self.selector.rows = {}
            for row in self.selector.pool:
                row.press_valid = False
                row.opacity = 0
                row.disabled = True
        self.selector.scroll_y = self.list_scroll_y
        self._reset_selector_top = False
        self.selector._geometry_trigger()
        elapsed = (perf_counter() - start) * 1000
        self.emit(
            'performance',
            operation='console_refresh',
            duration_ms=round(elapsed, 3),
            over_100_ms=elapsed > 100,
        )

    def placement_warning(self, identifier):
        placed = C.placement(self.plan, identifier)
        if not self._summary or placed is None:
            return False
        return C.candidate_issue(
            self.plan, identifier, placed['shape_id'], placed['row'], placed['column']
        ) is not None or any(n['item_id'] == identifier for n in self._summary['notes'])

    def save(self):
        snapshot = deepcopy(self.plan)

        def done(result):
            if result:
                self.notice = 'Plan konnte nicht gesichert werden; andere Ansichten bleiben nutzbar'
                self.refresh()

        def work():
            try:
                self.store.put(snapshot)
                return None
            except Exception as error:
                return str(error)

        self.inventory.p.submit(work, done)

    def select_piece(self, identifier, *, toggle=True):
        record = self.record(identifier)
        if record is None:
            return
        if self.shape(record) not in C.geometry()['shapes']:
            self.close()
            self.inventory.edit(record)
            return
        self.selected = None if toggle and self.selected == identifier else identifier
        self.notice = (
            'Leuchtendes Feld antippen' if self.selected else 'Auswahl beendet'
        )
        self.refresh()
        self.footer.text = self.notice + ' · Werte / Zurück'
        notice = self.assignment_notice(identifier)
        if notice:
            self.notice = notice
            self.footer.text = notice

    def assignment_notice(self, identifier):
        return C.assignment_notice(
            self.plan,
            self.inventory.store.records,
            self.inventory.store.archived,
            identifier,
        )

    def _output_matches(self, identifier, cells, action):
        from kivy.graphics import Color, Rectangle

        if (
            not self.popup
            or not self.app.active_debug
            or self.app.active_debug[0] is not self.popup
        ):
            return False
        expected = (0.23, 0.52, 0.33) if action == 'place' else (0.12, 0.16, 0.21)
        rectangles, color = [], None
        for instruction in self.board.canvas.children:
            if isinstance(instruction, Color):
                color = instruction.rgba[:3]
            elif isinstance(instruction, Rectangle):
                rectangles.append((instruction, color))
        for row, column in cells:
            x, y = self.board.origin(row, column)
            unit = self.board.width / 5
            actual = next(
                (
                    color
                    for rect, color in rectangles
                    if rect.pos[0] <= x + unit / 2 <= rect.pos[0] + rect.size[0]
                    and rect.pos[1] <= y + unit / 2 <= rect.pos[1] + rect.size[1]
                ),
                None,
            )
            if actual is None or any(
                abs(a - b) > 0.01 for a, b in zip(actual, expected)
            ):
                return False
        widget = next(
            (w for key, _, w in self.selector.rendered_rows() if key == identifier),
            None,
        )
        if widget is None or not widget.opacity or widget.disabled:
            return False
        label = widget.parts['notes']
        text = getattr(label._label, 'text', '')
        required, excluded = (
            ('im Plan', 'passt noch')
            if action == 'place'
            else ('passt noch', 'im Plan')
        )
        if (
            required not in text
            or excluded in text
            or label.texture is None
            or not label.texture.id
        ):
            return False

        def bound(canvas):
            for instruction in canvas.children:
                if (
                    isinstance(instruction, Rectangle)
                    and instruction.texture is label.texture
                    and min(instruction.size) > 0
                ):
                    return True
                if hasattr(instruction, 'children') and bound(instruction):
                    return True
            return False

        return bound(label.canvas)

    def drop(self, identifier, row, column):
        from time import perf_counter

        started = perf_counter()
        token = self.app.debug.performance.start('console_action')
        record = self.record(identifier)
        reason = (
            'Stück entfernt'
            if record is None
            else C.set_piece(self.plan, record, row, column)
        )
        if reason:
            self.notice = reason
            self.emit('console_drop_rejected', reason=reason)
        else:
            notice = self.assignment_notice(identifier)
            self._placement_changed = True
            self.notice = 'Gesetzt' + (' · ' + notice if notice else '')
            self.selected = None
            self.save()
            self.emit('console_drop_accepted')
            observer = getattr(self, 'output_observer', None)
            if observer is not None:
                cells = C.occupied(self.shape(record), row, column)
                observer.arm(
                    'place',
                    lambda: self._output_matches(identifier, cells, 'place'),
                    started=started,
                )
        self.refresh()
        self.app.debug.performance.finish(token, frame=True)

    def back(self):
        if (
            not self.popup
            or not self.app.active_debug
            or self.app.active_debug[0] is not self.popup
        ):
            return False
        if self.root.drag or self.root.pending:
            self.root.cancel('BACK')
            return True
        if self.selected:
            self.selected = None
            self.notice = 'Auswahl beendet'
            self.footer.text = 'Auswahl beendet · Werte / Zurück'
            self.refresh()
            return True
        return False

    def suspend(self):
        self.output_observer.cancel()
        if self.root:
            self.root.cancel('BACKGROUND_OR_SCREEN_OFF')

    def leave(self):
        self.selected = None
        self.notice = ''
        self.save()
        self.close()
        self.inventory.menu()

    def setup(self):
        self.close()
        actions = [('Charakter wählen', self.choose_character)]
        for mask in C.geometry()['masks']:
            actions.append(('Typ ' + mask[-1], lambda m=mask: self.set_mask(m)))
        actions.extend(
            [
                ('Form filtern', self.choose_shape_filter),
                ('Typ filtern', self.choose_type_filter),
                ('Zurück', self.show),
            ]
        )
        popup = self.inventory.settings.popup('Charakter / Konsolentyp', actions)
        self.draw_action_shapes(
            popup, [C.usable(m) for m in C.geometry()['masks']], offset=1
        )

    def draw_action_shapes(self, popup, shapes, offset=0):
        # Draw our own coordinate silhouettes beside actual buttons, never screenshots.
        buttons = list(self.app.active_debug[1].values())
        for button, cells in zip(buttons[offset:], shapes):
            glyph = ShapeGlyph(cells, size_hint=(None, None), size=(dp(38), dp(38)))
            button.add_widget(glyph)

            def position(b, *_, g=glyph):
                g.pos = (b.x + dp(6), b.center_y - dp(19))

            button.bind(pos=position, size=position)
            position(button)
            button.padding = (dp(46), dp(8))
            button.halign = 'center'

    def choose_character(self):
        entries = [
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
        ]
        entries.append(('Unbekannter Charakter / manuell', None))

        def choose(value):
            self.plan['character_id'] = value
            ch = C.character_geometry(value)
            if ch:
                self.plan['mask_id'] = ch['mask_id']
            self.save()
            self.show()

        self.inventory.select(
            'Charakter der Konsole', entries, choose, on_cancel=self.show
        )

    def set_mask(self, mask):
        self.plan['mask_id'] = mask
        self.save()
        self.notice = 'Vorhandene Platzierungen bleiben erhalten'
        self.show()

    def choose_shape_filter(self):
        self.close()
        entries = [('Alle Formen', None)] + [
            (r['name'], k) for k, r in C.geometry()['shapes'].items()
        ]
        self.inventory.select(
            'Formfilter',
            entries,
            lambda value: self.set_filter('shape_filter', value),
            on_cancel=self.show,
        )

    def choose_type_filter(self):
        self.close()
        self.inventory.select(
            'Typfilter',
            [('Alle Typen', None)] + [(k, k) for k in ['II', 'III', 'IV']],
            lambda value: self.set_filter('type_filter', value),
            on_cancel=self.show,
        )

    def set_filter(self, key, value):
        changed = getattr(self, key) != value
        setattr(self, key, value)
        if changed:
            self._reset_selector_top = True
            self.list_scroll_y = 1
            self.selector.scroll_y = 1
        self.show()

    def piece_actions(self, identifier):
        self.close()
        record = self.record(identifier)
        notes = [
            (
                'Modul fehlt im Inventar'
                if n['status'] == 'Stück entfernt'
                else n['status']
            )
            for n in self.presentation.summary(
                self.plan,
                self.inventory.store.records,
                self.inventory.store.archived,
                checksum_matches=self.inventory.store.checksum_matches,
            )['notes']
            if n['item_id'] == identifier
        ]
        actions = []
        if record:
            actions.extend(
                [
                    ('Werte ansehen', lambda: self.show_piece_values(record)),
                    ('Verschieben', lambda: self.select_and_show(identifier)),
                ]
            )
        actions.extend(
            [
                ('Aus Plan entfernen', lambda: self.remove(identifier)),
                ('Zurück', self.show),
            ]
        )
        self.inventory.settings.popup(
            'Modul im Plan' + ('\n' + '; '.join(notes) if notes else ''), actions
        )

    def show_piece_values(self, record):
        from .inventory_adapter import components

        rows = []
        for _, node, active in components(record):
            stat = fact_value(node['stat_id'])
            value = fact_value(node['value'])
            unit = fact_value(node['unit'])
            rows.append(
                (
                    display_choice('', stat or 'Stat unbekannt', self.app.vm.catalog)
                    + ': '
                    + ('unbekannt' if value is None else display_number(value))
                    + ' '
                    + unit_label(unit)
                    + (
                        ' · gesperrt'
                        if active is False
                        else ' · Freischaltung unbekannt'
                        if active is None
                        else ''
                    ),
                    self.show,
                )
            )
        rows.append(('Zurück', self.show))
        self.inventory.settings.popup('Modulwerte', rows)
        for button in self.app.active_debug[1].values():
            button._nte_diagnostic_label = 'Konsole: Werteanzeige'

    def select_and_show(self, identifier):
        self.show()
        self.select_piece(identifier)

    def remove(self, identifier):
        started = perf_counter()
        placement = C.placement(self.plan, identifier)
        if placement:
            cells = C.occupied(
                placement['shape_id'], placement['row'], placement['column']
            )
            self.output_observer.arm(
                'remove',
                lambda: self._output_matches(identifier, cells, 'remove'),
                started=started,
            )
        C.remove_piece(self.plan, identifier)
        if placement is not None:
            self.notice = 'Entfernt'
        self._placement_changed = placement is not None
        self.save()
        self.show()

    def values(self):
        self.close()
        r = self.presentation.summary(
            self.plan,
            self.inventory.store.records,
            self.inventory.store.archived,
            checksum_matches=self.inventory.store.checksum_matches,
        )
        actions = [
            (label, self.show)
            for label in dict.fromkeys(
                'Modul fehlt im Inventar'
                if n['status'] == 'Stück entfernt'
                else n['status']
                for n in r['notes']
            )
        ]
        for row in r['totals']:
            label = display_choice('', row['stat_id'], self.app.vm.catalog)
            label += (
                ': '
                + ('mindestens ' if row['at_least'] else '')
                + display_number(row['value'])
                + ' '
                + unit_label(row['unit'])
            )
            if row['missing']:
                label += ' · ' + str(row['missing']) + ' Angaben fehlen'
            actions.append((label, self.show))
        actions.extend(
            [
                (
                    str(r['occupied'])
                    + ' von 20 Feldern · '
                    + ' · '.join(
                        'Typ ' + kind + ': ' + str(count)
                        for kind, count in r['types'].items()
                    ),
                    self.show,
                ),
                ('Unbekannte Angaben: ' + str(r['unknown_components']), self.show),
                ('Set-Effekte und Konsolenbonus fehlen. Keine Bewertung.', self.show),
                ('Für ein anderes Gerät auch das Inventar exportieren.', self.show),
                ('Zurück', self.show),
                ('Zurück zum Inventar', self.leave),
            ]
        )
        self.inventory.settings.popup('Werte der gesetzten Module', actions)
        for button in self.app.active_debug[1].values():
            button._nte_diagnostic_label = 'Konsole: Werteanzeige'

    def plan_actions(self):
        self.close()
        actions = [
            ('Pläne öffnen', self.choose_plan),
            ('Neuer Plan', self.create_plan),
            ('Umbenennen', self.rename),
            ('Kopieren', self.copy_plan),
            ('Alles leeren …', self.confirm_clear),
            ('Plan löschen …', self.confirm_delete),
            ('Diesen Plan exportieren', lambda: self.export_plans(self.plan['id'])),
            ('Alle Pläne exportieren', self.export_plans),
            ('Pläne importieren', self.import_dialog),
            ('Zurück', self.show),
            ('Zurück zum Inventar', self.leave),
        ]
        if self.store.notices:
            actions.insert(0, ('Planhinweise', self.plan_notices))
        self.inventory.settings.popup('Planaktionen', actions)

    def choose_plan(self):
        entries = [(p['name'], p['id']) for p in self.store.plans]

        def selected(identifier):
            self.selected = None
            self.notice = ''
            self.plan = deepcopy(
                next(p for p in self.store.plans if p['id'] == identifier)
            )
            self.save()
            self.show()

        self.inventory.select(
            'Gespeicherte Pläne', entries, selected, private=True, on_cancel=self.show
        )

    def create_plan(self):
        self.selected = None
        self.notice = ''
        self.plan = C.new_plan(self.plan['character_id'])
        self.save()
        self.show()

    def copy_plan(self):
        self.selected = None
        self.notice = ''
        self.plan = deepcopy(self.plan)
        self.plan['id'] = str(uuid.uuid4())
        self.plan['name'] += ' (Kopie)'
        self.save()
        self.show()

    def rename(self):
        widget = DesignTextInput(
            text=self.plan['name'],
            multiline=False,
            size_hint_y=None,
            height=dp(52),
            font_name='NTEText',
        )

        widget._nte_textual = True
        widget._nte_diagnostic_label = 'Konsole: Planname'
        if self.app.numeric_mirror is not None:
            self.app.numeric_mirror.attach(widget)

        def accept():
            if widget.text.strip():
                self.plan['name'] = widget.text.strip()
                self.save()
                self.show()

        popup = self.inventory.settings.popup(
            'Planname', [('Übernehmen', accept), ('Abbrechen', self.show)]
        )
        popup.children[0].add_widget(widget, index=1)
        widget._nte_diagnostic_label = 'Konsole: Planname'
        self.inventory.settings.name_input = widget
        widget.bind(
            focus=lambda w, value: self.emit(
                'console_private_input', focused=bool(value)
            ),
            text=lambda w, _: self.emit('console_private_input', focused=bool(w.focus)),
        )

    def confirm_clear(self):
        def yes():
            self.plan['placements'] = []
            self.notice = 'Geleert'
            self.save()
            self.show()

        self.inventory.settings.popup(
            'Alle Module aus diesem Plan entfernen?',
            [('Leeren bestätigen', yes), ('Abbrechen', self.show)],
        )

    def confirm_delete(self):
        def yes():
            self.selected = None
            if self.store.read_only:
                self.notice = 'Plan aus neuerer App-Version: Löschen ist nicht möglich'
                self.show()
                return
            identifier = self.plan['id']
            self.inventory.p.submit(
                lambda: self.store.delete(identifier, confirmed=True),
                lambda _: self.open_current(),
            )

        self.inventory.settings.popup(
            'Diesen Plan löschen? Inventar bleibt erhalten.',
            [('Löschen bestätigen', yes), ('Abbrechen', self.show)],
        )

    def shape_choice(self, spec):
        self.close()
        shapes = C.geometry()['shapes']

        def chosen(identifier):
            self.inventory.draft.set_value('native_shape_id', identifier)
            kind = fact_value(self.inventory.draft.record['module_type'])
            if kind is None:
                self.inventory.draft.set_value(
                    'module_type', shapes[identifier]['module_type']
                )
            self.inventory.form()

        actions = [
            (r['name'] + ' · Typ ' + r['module_type'], lambda key=k: chosen(key))
            for k, r in shapes.items()
        ]
        actions.append(
            (
                'Form unbekannt',
                lambda: (
                    self.inventory.draft.set_unknown('native_shape_id'),
                    self.inventory.form(),
                ),
            )
        )
        actions.append(('Zurück', self.inventory.form))
        popup = self.inventory.settings.popup('Modulform wählen', actions)
        self.draw_action_shapes(popup, [r['cells'] for r in shapes.values()])

    def plan_notices(self):
        self.close()
        actions = [(note, self.show) for note in self.store.notices] + [
            ('Zurück', self.show)
        ]
        self.inventory.settings.popup('Planhinweise', actions)

    def export_plans(self, identifier=None):
        from .console_transfer import export_plans

        def ready(chunks):
            self.export_queue = list(enumerate(chunks, 1))
            self.offer_plan_export()

        self.inventory.p.submit(lambda: export_plans(self.store, identifier), ready)

    def offer_plan_export(self):
        from .document_delivery import offer_json

        if not self.export_queue:
            self.inventory.settings.notice(
                'Pläne bereitgestellt. Für ein anderes Gerät auch das Inventar exportieren.'
            )
            return
        number, payload = self.export_queue[0]

        def done(success):
            if success:
                self.export_queue.pop(0)
                self.offer_plan_export()
            else:
                self.inventory.settings.notice('Export abgebrochen; nichts gekürzt.')

        offer_json(
            self.inventory.settings,
            payload,
            'NTE_Konsolenplaene_' + str(number) + '.json',
            'Konsolenpläne exportieren',
            done,
        )

    def import_dialog(self):
        from .console_transfer import MAX_BYTES

        self.inventory.settings.import_dialog(
            callback=self.import_payload, max_bytes=MAX_BYTES, kind='Konsolenpläne'
        )

    def import_payload(self, payload):
        if payload is None:
            return
        from .console_transfer import import_plans

        def work():
            try:
                return import_plans(self.store, payload), None
            except Exception as error:
                return None, str(error)

        def done(result):
            data, error = result
            if error:
                from .presentation_messages import human_message

                self.inventory.settings.popup(
                    human_message(error), [('Schließen', self.show)]
                )
                return
            from .presentation_messages import displayed_rows

            details = [
                r['name'] + ': ' + r['display_result'] + ' – ' + r['display_reason']
                for r in displayed_rows(data['rows'])
            ]
            self.inventory.settings.show_messages(
                'Konsole – Importergebnis',
                details,
                summary=data['summary'],
                on_close=self.show,
            )

        self.inventory.p.submit(work, done)
