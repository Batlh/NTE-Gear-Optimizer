"""Web I/O boundary around unchanged native Python stores, no duplicate codec.

In Pyodide the stores write MEMFS using their original atomic/generation logic.
Only their resulting raw UTF-8 files cross the boundary to one IndexedDB
transaction. An ACK advances the durable baseline; an aborted write does not.
"""

from nte_gear_optimizer_app.presentation_messages import displayed_rows, human_message
from copy import deepcopy
import hashlib
from pathlib import Path, PurePosixPath
import uuid

from nte_gear_optimizer_app import comparison_storage as S
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.inventory_draft import RecordDraft, new_record, summary
from nte_gear_optimizer_app.inventory_fields import fields, display_choice
from nte_gear_optimizer_app.inventory_adapter import adapt_piece, reference_status
from nte_gear_optimizer_app.inventory_codec import fact_value
from nte_gear_optimizer_app.inventory_canonical import display_integer, display_number
from nte_gear_optimizer_app.numeric_domains import NUMERIC_FIELDS
from nte_gear_optimizer_app.game_names import (
    available_languages,
    bundled_names,
    bundled_supports,
    select_language,
)
from nte_gear_optimizer_app.import_control import (
    ImportControl,
    summary_counts,
    summary_text,
)


class WebStorage:
    def __init__(self, vm, directory, version, *, emit=None):
        self.vm, self.directory, self.version = vm, Path(directory), version
        self.directory.mkdir(parents=True, exist_ok=True)
        self.baseline = {}
        self.pending = None
        self.comparison_files = {}
        self.comparison_attempt = None
        self.emit = emit or (lambda value: None)
        self.import_control = None
        self.storage_notices = []
        self.plan = None
        self.draft = None
        self.comparisons = S.ComparisonStore(self.directory, vm.catalog, version)
        self.inventory = InventoryStore(self.directory, vm.catalog, version)
        from nte_gear_optimizer_app.inventory_cards import CardIndex

        self.card_index = CardIndex()
        from nte_gear_optimizer_app.console_web import WebConsole

        self.console = WebConsole(self)

    def raw_files(self, scope='all'):
        return {
            p.relative_to(self.directory).as_posix(): p.read_text(
                encoding='utf-8', newline=''
            )
            for p in sorted(
                self.directory.iterdir()
                if scope == 'comparisons'
                else self.directory.rglob('*')
            )
            if p.is_file()
        }

    @staticmethod
    def hashes(files):
        return {
            name: hashlib.sha256(text.encode('utf-8')).hexdigest()
            for name, text in files.items()
        }

    def hydrate(self, files):
        for name, text in files.items():
            path = PurePosixPath(name)
            if path.is_absolute() or '..' in path.parts or '\\' in name:
                self.storage_notices.append(
                    'Lokale Datei mit ungültigem Pfad nicht geladen: ' + name
                )
                continue
            target = self.directory / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding='utf-8', newline='')
        self.baseline = self.hashes(files)
        self.comparison_files = {
            n: text
            for n, text in files.items()
            if n in ('comparisons.json', 'comparisons.json.bak')
        }
        self.comparison_attempt = None
        self.comparisons.load()
        try:
            select_language(self.comparisons.game_names_language)
        except ValueError:
            pass
        if self.comparisons.current:
            S.restore(self.vm, self.comparisons.current['state'])
            if self.vm.step == 3:
                self.vm.calculate()
        self.inventory.build_ids = {r['id'] for r in self.comparisons.records}
        self.inventory.load()
        self.card_index.warm(self.inventory.records, self.vm.catalog)
        self.console.store.load()

    def stage(self, scope='all'):
        files = self.raw_files(scope)
        hashes = self.hashes(files)
        scoped_baseline = {
            n: v
            for n, v in self.baseline.items()
            if scope != 'comparisons' or '/' not in n
        }
        changed = {
            n: text for n, text in files.items() if self.baseline.get(n) != hashes[n]
        }
        removed = sorted(set(scoped_baseline) - set(files))
        if not changed and not removed:
            return None
        token = uuid.uuid4().hex
        self.pending = (
            token,
            {
                **{n: v for n, v in self.baseline.items() if n not in scoped_baseline},
                **hashes,
            },
            changed,
            removed,
        )
        return {
            'token': token,
            'files': changed,
            'removed': removed,
            'comparison_transaction': self.comparison_attempt is not None,
        }

    def ack(self, token):
        if not self.pending or token != self.pending[0]:
            raise S.StorageError('Speicherbestätigung gehört nicht zum Vorgang')
        self.baseline = self.pending[1]
        for name in self.pending[3]:
            self.comparison_files.pop(name, None)
        self.comparison_files.update(
            {
                name: text
                for name, text in self.pending[2].items()
                if name in ('comparisons.json', 'comparisons.json.bak')
            }
        )
        self.pending = None
        self.comparison_attempt = None

    def begin_comparison(self):
        # Snapshot only this explicit command, not the inventory on every input.
        self.comparison_attempt = {
            'vm': S.snapshot(self.vm),
            'visible_result': deepcopy(self.vm.last_result),
            'working_files': {
                name: (self.directory / name).read_text(encoding='utf-8', newline='')
                for name in ('comparisons.json', 'comparisons.json.bak')
                if (self.directory / name).is_file()
            },
            'metadata': {
                name: deepcopy(getattr(self.comparisons, name))
                for name in (
                    'records',
                    'current',
                    'held_records',
                    'held_current',
                    'notices',
                    'read_only',
                )
            },
        }

    def reject_comparison(self, token=None):
        if token is not None and (not self.pending or token != self.pending[0]):
            raise S.StorageError('Speicherabbruch gehört nicht zum Vorgang')
        attempt = self.comparison_attempt
        if attempt is None:
            return
        for name, value in attempt['metadata'].items():
            setattr(self.comparisons, name, value)
        S.restore(self.vm, attempt['vm'])
        # Retain this runtime-only view result with its unchanged inputs. It is
        # never written to a comparison file or exported as stored output.
        self.vm.last_result = attempt['visible_result']
        # MEMFS is speculative until the browser transaction completes. Restore
        # the exact pre-command working bytes and named records. This includes
        # an unsaved autosave draft after an earlier storage failure; IndexedDB
        # remains at the separate confirmed baseline until a real ACK.
        for name in ('comparisons.json', 'comparisons.json.bak'):
            path = self.directory / name
            if name in attempt['working_files']:
                path.write_text(
                    attempt['working_files'][name], encoding='utf-8', newline=''
                )
            elif path.exists():
                path.unlink()
        self.comparison_attempt = None
        self.pending = None

    def recovery_export(self, name):
        record = S.make_record(
            self.vm, name or 'Nicht gesicherter Entwurf', S.data_stamp(self.vm.catalog)
        )
        origin = self.comparisons.current
        if origin:
            record['data_stamp'] = deepcopy(origin['data_stamp'])
            record['modified'] = origin['modified']
            if 'inventory_refs' in origin:
                record['inventory_refs'] = deepcopy(origin['inventory_refs'])
        record = S.seal(record)
        return {
            'files': [
                S.canonical(
                    S.envelope([record], S.data_stamp(self.vm.catalog), self.version)
                ).decode('utf-8')
            ]
        }

    def local_new_comparison(self):
        from nte_gear_optimizer_app.viewmodel import ComparisonViewModel

        S.restore(self.vm, S.snapshot(ComparisonViewModel(self.vm.catalog)))
        self.comparisons.current = None
        return None

    def autosave(self, *, edited):
        self.comparisons.save_current(self.vm, edited=edited)

    def status(self):
        current = self.comparisons.current
        warning = []
        if current and not S.is_current_stamp(self.vm.catalog, current['data_stamp']):
            warning.append(
                'Anderer Datenstand – vorläufig. Nur ausdrücklich auf aktuellen Stand übernehmen.'
            )
        if current and current['modified']:
            warning.append('verändert')
        references = {}
        for slot, reference in (current or {}).get('inventory_refs', {}).items():
            references[slot] = reference_status(
                reference,
                self.inventory.records,
                self.inventory.archived,
                getattr(self.vm, 'item_' + slot),
                checksum_matches=self.inventory.checksum_matches,
            )
        foreign_names = {
            r['name'] + ': anderer Datenstand – vorläufig'
            for r in self.comparisons.records
        }
        return {
            'game_names_language': self.comparisons.game_names_language,
            'game_names_languages': available_languages(
                bundled_names(), bundled_supports
            ),
            'current_foreign': bool(
                current
                and not S.is_current_stamp(self.vm.catalog, current['data_stamp'])
            ),
            'warnings': warning,
            'notices': self.storage_notices
            + [note for note in self.comparisons.notices if note not in foreign_names]
            + self.inventory.notices
            + (
                [
                    f'{self.comparisons.newer_count() + self.inventory.newer_count()} Einträge benötigen eine neuere App-Version; sie bleiben erhalten.'
                ]
                if self.comparisons.newer_count() + self.inventory.newer_count()
                else []
            ),
            'named': [
                {
                    'id': r['id'],
                    'name': r['name'],
                    'modified': r['modified'],
                    'foreign': not S.is_current_stamp(self.vm.catalog, r['data_stamp']),
                }
                for r in self.comparisons.records
            ],
            'inventory_count': len(self.inventory.all_records()),
            'references': references,
            'limits': {
                'comparisons_bytes': S.MAX_BYTES,
                'comparisons_records': S.MAX_RECORDS,
            },
        }

    def find(self, identifier):
        return next(r for r in self.inventory.all_records() if r['id'] == identifier)

    def refs(self, identifier):
        records = self.comparisons.records + (
            [{**self.comparisons.current, 'name': 'Aktueller Vergleich (automatisch)'}]
            if self.comparisons.current
            else []
        )
        return [
            r['name']
            for r in records
            if any(
                v.get('item_id') == identifier
                for v in r.get('inventory_refs', {}).values()
            )
        ] + ['Konsole: ' + name for name in self.console.store.references(identifier)]

    def operation(self, message):
        critical = message['op'] in (
            'store_named',
            'store_new_comparison',
            'store_rename',
            'store_delete_named',
            'store_adopt_stamp',
        ) or (message['op'] == 'store_import' and message.get('type') == 'comparisons')
        if critical:
            self.begin_comparison()
        try:
            return self._operation(message)
        except Exception:
            if critical:
                self.reject_comparison()
            raise

    def _operation(self, message):
        op = message['op']
        if op == 'store_recovery_export':
            return self.recovery_export(message.get('name'))
        if op == 'store_new_local':
            return self.local_new_comparison()
        if op.startswith('store_console_'):
            return self.console.operation(message)
        if op == 'store_new_check':
            from nte_gear_optimizer_app.comparison_actions import has_unsaved

            return {'needs_confirmation': has_unsaved(self.vm, self.comparisons)}
        if op == 'store_new_notice':
            from nte_gear_optimizer_app.comparison_actions import (
                saved_comparison_notice,
            )

            return {'notice': saved_comparison_notice(self.vm, self.comparisons)}
        if op == 'store_new_comparison':
            from nte_gear_optimizer_app.comparison_actions import start_new

            return start_new(self.vm, self.comparisons)
        if op == 'store_import':
            self.import_control = WebProgress(self.emit)
            import base64

            payload = (
                base64.b64decode(message['payload_b64'], validate=True)
                if 'payload_b64' in message
                else message['text'].encode('utf-8')
            )
            if message['type'] == 'comparisons':
                result = self.comparisons.import_file(
                    payload, control=self.import_control
                )
                counts = summary_counts(result['summary'])
                return {
                    'view': 'import_result',
                    'rows': displayed_rows(result['summary']),
                    'counts': counts,
                    'summary': summary_text(counts),
                    'progress': self.import_control.snapshot(),
                }
            self.inventory.build_ids = {r['id'] for r in self.comparisons.records}
            self.plan = self.inventory.plan_import(payload, control=self.import_control)
            if self.plan['conflicts']:
                return {
                    'view': 'conflicts',
                    'conflicts': [
                        {
                            'id': c['incoming']['id'],
                            'existing': summary(c['existing'], self.vm.catalog),
                            'incoming': summary(c['incoming'], self.vm.catalog),
                        }
                        for c in self.plan['conflicts']
                    ],
                }
            return self.finish_import({})
        elif op == 'store_import_choices':
            return self.finish_import(message['choices'])
        elif op == 'store_game_names':
            language = message['language']
            if language not in available_languages(bundled_names(), bundled_supports):
                raise S.StorageError(
                    'Keine vollständig darstellbaren Namen für diese Sprache'
                )
            self.comparisons.save_settings(
                self.comparisons.keep_screen_on, game_names_language=language
            )
            select_language(language)
            return None
        elif op == 'store_named':
            return self.comparisons.save_named(
                self.vm, message['name'], overwrite=message.get('confirmed', False)
            )
        if op == 'store_load_named':
            record = next(
                r for r in self.comparisons.records if r['id'] == message['id']
            )
            S.restore(self.vm, record['state'])
            self.comparisons.current = deepcopy(record)
            self.comparisons.save_current(self.vm)
            if self.vm.step == 3:
                self.vm.calculate()
        elif op == 'store_rename':
            self.comparisons.rename(message['id'], message['name'])
        elif op == 'store_delete_named':
            self.comparisons.delete(message['id'])
        elif op == 'store_adopt_stamp':
            self.comparisons.adopt_current_data_stamp(
                confirmed=message.get('confirmed', False)
            )
        elif op == 'store_export':
            chunks = (
                self.inventory.export(message.get('kind'))
                if message['type'] == 'inventory'
                else [self.comparisons.export()]
            )
            return {'files': [p.decode('utf-8') for p in chunks]}
        elif op == 'store_inventory_adopt_all':
            return {
                'adopted': self.inventory.adopt_all_data_stamps(
                    confirmed=message.get('confirmed', False)
                )
            }
        elif op == 'store_inventory_index':
            archived = message.get('archived', False)
            from nte_gear_optimizer_app.inventory_cards import (
                equipped_index,
                distinguish,
            )

            records = self.inventory.all_records()
            carriers = equipped_index(records, self.vm.catalog, self.inventory.archived)
            cards = distinguish(
                {
                    r['id']: self.card_index.get(r, self.vm.catalog, carriers)
                    for r in records
                    if r['record_type'] != 'ASSIGNMENT'
                }
            )

            return {
                'stamp_count': self.inventory.different_stamp_count(),
                'rows': [
                    {
                        'id': r['id'],
                        'label': summary(r, self.vm.catalog),
                        'card': cards.get(r['id']),
                        'type': r['record_type'],
                        'archived': r['id'] in self.inventory.archived,
                    }
                    for r in self.inventory.all_records()
                    if (r['id'] in self.inventory.archived) == archived
                    and (not message.get('kind') or r['record_type'] == message['kind'])
                ],
            }
        elif op == 'store_draft':
            record = (
                self.find(message['id'])
                if message.get('id')
                else new_record(message['kind'], self.vm.catalog)
            )
            self.draft = RecordDraft(record, self.vm.catalog)
            return self.form()
        elif op == 'store_draft_field':
            if message.get('unknown'):
                self.draft.set_unknown(message['path'])
            else:
                field = next(
                    f
                    for f in fields(self.draft.record, self.vm.catalog)
                    if f['path'] == message['path']
                )
                self.draft.set_value(
                    message['path'],
                    message['value'],
                    integer=field['kind'] == 'integer',
                    numeric=field['kind'] == 'decimal',
                )
            return self.form()
        elif op == 'store_draft_save':
            record, _ = self.draft.validated()
            self.inventory.put(record, edited=True)
        elif op == 'store_archive':
            self.inventory.archive(message['id'])
        elif op == 'store_restore':
            self.inventory.restore(message['id'])
        elif op == 'store_delete_preview':
            return {'references': self.refs(message['id'])}
        elif op == 'store_hard_delete':
            self.inventory.hard_delete(
                message['id'],
                confirmed=message.get('confirmed', False),
                acknowledged_refs=message.get('references', []),
                references=self.refs(message['id']),
            )
        elif op == 'store_take_preview':
            return self.take(message, False)
        elif op == 'store_take':
            return self.take(message, True)
        else:
            raise S.StorageError('Unbekannter Speichervorgang')

    def finish_import(self, choices):
        plan = self.plan
        if plan is None:
            raise S.StorageError('Kein offener Import')
        changed = self.inventory.apply_import(
            plan, choices, control=self.import_control
        )
        rows = deepcopy(plan['summary'])
        remaps = {row['id']: row['stored_id'] for row in changed if 'stored_id' in row}
        incoming = list(plan['additions'])
        for conflict in plan['conflicts']:
            item = conflict['incoming']
            if choices[item['id']] == 'skip':
                rows.append(
                    {
                        'id': item['id'],
                        'result': 'übersprungen',
                        'reason': 'Ausdrückliche Konfliktentscheidung',
                    }
                )
            else:
                incoming.append(item)
        active = {r['id']: r for r in self.inventory.records}
        deferred = {r['record']['id']: r for r in self.inventory.deferred}
        for item in incoming:
            identifier = remaps.get(item['id'], item['id'])
            if identifier in deferred:
                rows.append(
                    {
                        'id': identifier,
                        'name': summary(item, self.vm.catalog),
                        'result': 'zurückgestellt',
                        'reason': deferred[identifier]['reason'],
                    }
                )
            else:
                stored = active[identifier]
                rows.append(
                    {
                        'id': identifier,
                        'name': summary(stored, self.vm.catalog),
                        'result': 'markiert' if stored['modified'] else 'übernommen',
                        'reason': 'Prüfsumme abweichend oder bereits verändert'
                        if stored['modified']
                        else 'Gültiges Stück',
                    }
                )
        rows.extend(
            {
                'id': r.get('id') or str(r.get('index', 0) + 1),
                'result': 'abgewiesen',
                'reason': r['reason'],
            }
            for r in plan['rejected']
        )
        counts = summary_counts(rows)
        self.plan = None
        return {
            'view': 'import_result',
            'rows': displayed_rows(rows),
            'counts': counts,
            'summary': summary_text(counts),
            'progress': self.import_control.snapshot(),
        }

    def form(self):
        form = fields(self.draft.record, self.vm.catalog)
        for field in form:
            value = self.draft.record
            for key in field['path'].split('.'):
                value = value[int(key)] if isinstance(value, list) else value[key]
            value = fact_value(value)
            field['display'] = (
                ''
                if value is None
                else display_integer(value)
                if field['kind'] == 'integer'
                else display_number(value)
                if field['kind'] == 'decimal'
                else str(value)
            )
            field['choice_labels'] = {
                str(v): display_choice(field['path'], v, self.vm.catalog)
                for v in field['choices']
            }
        return {
            'record': self.draft.record,
            'fields': form,
            'errors': {
                key: human_message(value) for key, value in self.draft.errors.items()
            },
            'raw_inputs': self.draft.raw_inputs,
        }

    def take(self, message, confirmed):
        record = self.find(message['id'])
        if record['id'] in self.inventory.archived:
            raise S.StorageError('Archiviertes Stück zuerst wiederherstellen')
        profile = {
            **self.vm.release(),
            **self.vm.profile(),
            'ScalingStat': self.vm.input_scaling_stat(),
        }
        result = adapt_piece(
            record, profile, input_fields=NUMERIC_FIELDS, slot=message['slot']
        )
        if confirmed:
            setattr(self.vm, 'item_' + message['slot'], deepcopy(result['inputs']))
            self.vm.last_result = None
            self.comparisons.save_current(self.vm, edited=True)
            current = deepcopy(self.comparisons.current)
            current.setdefault('inventory_refs', {})[message['slot']] = deepcopy(
                result['reference']
            )
            self.comparisons.commit(current=S.seal(current), replace_current=True)
        return result | {
            'display_notes': list(
                dict.fromkeys(human_message(note) for note in result['notes'])
            )
        }


class WebProgress(ImportControl):
    """Only observation differs: original cancellation/validation rules retained.

    Browser cancellation terminates the worker before any IndexedDB promotion;
    reopening uses the previous atomic transaction, never these MEMFS writes.
    """

    def __init__(self, emit):
        super().__init__()
        self.emit = emit
        self.emit(self.snapshot())

    def phase(self, step, steps, stage):
        super().phase(step, steps, stage)
        self.emit(self.snapshot())

    def progress(self, current, total, stage=None):
        super().progress(current, total, stage)
        if current == 0 or current == total or current % 100 == 0:
            self.emit(self.snapshot())

    def before_commit(self):
        super().before_commit()
        self.emit(self.snapshot())
