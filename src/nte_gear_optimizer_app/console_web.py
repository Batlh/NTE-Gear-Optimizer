"""Console presentation/commands; sole placement authority is native layout()."""

from .game_names import display_name
from copy import deepcopy
from nte_gear_optimizer_app import console_plans as C
from nte_gear_optimizer_app.console_transfer import export_plans, import_plans
from nte_gear_optimizer_app.console_presentation import ConsolePresentation
from nte_gear_optimizer_app.inventory_codec import fact_value
from nte_gear_optimizer_app.inventory_fields import display_choice
from nte_gear_optimizer_app.inventory_canonical import display_number


class WebConsole:
    def __init__(self, storage):
        self.storage = storage
        self.store = C.ConsolePlanStore(storage.directory)
        self.presentation = ConsolePresentation(storage.vm.catalog)
        self.selected = None
        self.shape_filter = self.type_filter = None
        self.notice = ''

    def current(self):
        return next(
            (p for p in self.store.plans if p['id'] == self.store.current_id), None
        )

    def record(self, identifier):
        return next(
            (
                r
                for r in self.storage.inventory.records
                if r['id'] == identifier
                and r['id'] not in self.storage.inventory.archived
                and r['record_type'] == 'MODULE'
            ),
            None,
        )

    def state(self):
        plan = self.current()
        geometry = C.geometry()
        result = {
            'plans': [{'id': p['id'], 'name': p['name']} for p in self.store.plans],
            'characters': [
                {
                    'id': r['character_id'],
                    'label': display_name(
                        'CHARACTER',
                        r['character_id'],
                        r['name'],
                        catalog=self.storage.vm.catalog,
                    ),
                }
                for r in geometry['characters']
            ],
            'masks': [{'id': k, 'label': 'Typ ' + k[-1]} for k in geometry['masks']],
            'shapes': [
                {
                    'id': k,
                    'label': v['name'],
                    'cells': v['cells'],
                    'type': v['module_type'],
                }
                for k, v in geometry['shapes'].items()
            ],
            'notice': self.notice,
            'notices': self.store.notices,
            'plan': deepcopy(plan),
            'selected': self.selected,
            'shape_filter': self.shape_filter,
            'type_filter': self.type_filter,
            'rows': [],
            'tap_places': {},
            'anchors': [],
            'selected_shape': [],
        }
        if plan is None:
            return result
        known_character = C.character_geometry(plan['character_id'])
        result['character_known'] = known_character is not None
        result['character_choice_id'] = (
            known_character['character_id'] if known_character else None
        )
        records = self.storage.inventory.records
        archived = self.storage.inventory.archived
        rows = self.presentation.rows(
            plan, records, archived, self.shape_filter, self.type_filter
        )
        result['rows'] = [
            {
                'id': identifier,
                'label': label,
                'shape_id': r['shape_id'],
                'card': self.presentation.cards[identifier],
            }
            for (label, identifier), r in zip(
                self.presentation.entries(rows, self.selected), rows
            )
        ]
        summary = self.presentation.summary(
            plan,
            records,
            archived,
            checksum_matches=self.storage.inventory.checksum_matches,
        )
        result['summary'] = summary
        result['totals'] = [
            {
                'label': display_choice('', r['stat_id'], self.storage.vm.catalog),
                'value': display_number(r['value']),
                'unit': {'FLAT': 'fest', 'PERCENT_POINTS': '%'}.get(
                    r['unit'], 'Einheit unbekannt'
                ),
                'missing': r['missing'],
                'at_least': r['at_least'],
            }
            for r in summary['totals']
        ]
        result['allowed'] = [list(cell) for cell in (C.usable(plan['mask_id']) or [])]
        result['placements'] = [
            p
            | {
                'cells': [
                    list(cell)
                    for cell in C.occupied(p['shape_id'], p['row'], p['column'])
                ]
            }
            for p in plan['placements']
        ]
        record = self.record(self.selected)
        if record:
            shape = fact_value(record.get('native_shape_id'))
            result['tap_places'] = {
                f'{r},{c}': list(anchor)
                for (r, c), anchor in C.tap_places(plan, record['id'], shape).items()
            }
            result['tap_rejections'] = {
                f'{r},{c}': C.tap_rejection_reason(plan, record['id'], shape, (r, c))
                for r in range(1, 6)
                for c in range(1, 6)
                if f'{r},{c}' not in result['tap_places']
            }
            result['anchors'] = [
                list(a) for a in C.possible_places(plan, record['id'], shape)
            ]
            result['selected_shape'] = (
                geometry['shapes'].get(shape, {}).get('cells', [])
            )
        return result

    def operation(self, message):
        action = message['op'].removeprefix('store_console_')
        plan = self.current()
        if action in ('new', 'open', 'copy', 'delete', 'leave'):
            self.notice = ''
        if action == 'export':
            return {
                'files': [
                    p.decode('utf-8')
                    for p in export_plans(self.store, message.get('id'))
                ]
            }
        if action == 'import':
            result = import_plans(self.store, message['text'].encode('utf-8'))
            from .presentation_messages import displayed_rows

            result = {**result, 'rows': displayed_rows(result['rows'])}
            self.selected = None
            return self.state() | {'import_result': result}
        if action == 'new':
            self.store.put(C.new_plan(self.storage.vm.character_id))
            self.selected = None
        elif action == 'open':
            target = next(p for p in self.store.plans if p['id'] == message['id'])
            self.store.put(target)
            self.selected = None
        elif action == 'select':
            identifier = message.get('id')
            self.selected = (
                None
                if identifier == self.selected and not message.get('force')
                else identifier
            )
        elif action == 'filter':
            self.shape_filter = message.get('shape')
            self.type_filter = message.get('type')
        elif action == 'leave':
            self.selected = None
        elif action not in ('state', 'select', 'filter', 'leave'):
            if plan is None:
                raise ValueError('Bitte zuerst einen Plan anlegen')
            plan = deepcopy(plan)
            if action == 'rename':
                name = message['name'].strip()
                if not name:
                    raise ValueError('Planname fehlt')
                plan['name'] = name
            elif action == 'copy':
                import uuid

                plan['id'] = str(uuid.uuid4())
                plan['name'] += ' (Kopie)'
                self.selected = None
            elif action == 'delete':
                self.store.delete(plan['id'], confirmed=message.get('confirmed', False))
                self.selected = None
                return self.state()
            elif action == 'clear':
                if not message.get('confirmed'):
                    raise ValueError('Leeren bestätigen')
                plan['placements'] = []
                self.selected = None
                self.notice = 'Geleert'
            elif action == 'character':
                plan['character_id'] = message.get('id')
                ch = C.character_geometry(plan['character_id'])
                if ch:
                    plan['mask_id'] = ch['mask_id']
            elif action == 'mask':
                plan['mask_id'] = message['id']
            elif action == 'remove':
                C.remove_piece(plan, message['id'])
                self.notice = 'Entfernt'
                self.selected = None
            elif action == 'drop':
                record = self.record(message['id'])
                if record is None:
                    raise ValueError('Modul fehlt im Inventar')
                reason = C.set_piece(plan, record, message['row'], message['column'])
                if reason:
                    raise ValueError(reason)
                self.notice = (
                    C.assignment_notice(
                        plan,
                        self.storage.inventory.records,
                        self.storage.inventory.archived,
                        record['id'],
                    )
                    or 'Gesetzt'
                )
                self.selected = None
            else:
                raise ValueError('Unbekannter Konsolenvorgang')
            self.store.put(plan)
        return self.state()
