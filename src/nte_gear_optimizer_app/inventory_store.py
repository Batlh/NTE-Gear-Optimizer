"""Atomic private inventory generations, explicit archive and conflict choices.

Each transport page obeys the Research cap. A small private commit pointer is
replaced only after every page and metadata file has been flushed. Previous
generations and .bak remain intact; no partial generation is ever promoted.
"""

from .data_stamps import is_current_stamp

from copy import deepcopy
from contextlib import nullcontext
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import uuid

from . import inventory_codec as I
from .comparison_storage import atomic_write, data_stamp, utc_now
from .inventory_canonical import canonical, seal


class InventoryStore:
    def __init__(self, directory, catalog, app_version, *, build_ids=()):
        self.directory = Path(directory) / 'inventory'
        self.path = self.directory / 'inventory.json'
        self.catalog, self.app_version = catalog, app_version
        self.build_ids = set(build_ids)
        self.records = []
        self.deferred = []
        self.held = []
        self.archived = set()
        self.notices = []
        self.diagnostics = {}
        self.read_only = False
        self._upgrade = None
        self._import_validation = None
        self._stamp_equivalents = {}

    def _read_json(self, path):
        with path.open('rb') as stream:
            payload = stream.read(I.MAX_BYTES + 1)
        if len(payload) > I.MAX_BYTES:
            raise I.InventoryError('INV-E03', 'Private Datei über 16 MiB')
        value = json.loads(payload.decode('utf-8'), object_pairs_hook=I._unique_pairs)
        return value, payload

    def _validation_context(self, records):
        # A cache is valid only for the same rules/catalog and build references.
        # It is derived on commit, never supplied by an inventory import.
        return {
            'cache_version': 'INVENTORY_VALIDATOR_3',
            'schema_sha256': hashlib.sha256(canonical(I.contract())).hexdigest(),
            'data_stamp': data_stamp(self.catalog),
            'build_references': {
                identifier: identifier in self.build_ids
                for identifier in sorted(
                    {
                        I.fact_value(record.get('build_id'))
                        for record in records
                        if record.get('record_type') == 'ASSIGNMENT'
                        and record.get('relationship') == 'PLANNED'
                        and I.fact_value(record.get('build_id')) is not None
                    }
                )
            },
        }

    def _matching_cache_context(self, cache):
        context = cache.get('context', {})
        references = context.get('build_references')
        if not isinstance(references, dict) or any(
            not isinstance(key, str) or not isinstance(value, bool)
            for key, value in references.items()
        ):
            return False
        # Metadata bytes have already passed their pointer-bound checksum.
        # Recheck the recorded reference presence before reading trusted pages.
        records = [
            {
                'record_type': 'ASSIGNMENT',
                'relationship': 'PLANNED',
                'build_id': {'state': 'KNOWN', 'value': key},
            }
            for key in references
        ]
        return context == self._validation_context(records)

    def _validation_cache(self, result):
        groups, indexes, diagnostics = [], {}, {}
        for identifier, warnings in result['diagnostics'].items():
            key = canonical(warnings)
            if key not in indexes:
                indexes[key] = len(groups)
                groups.append(warnings)
            diagnostics[identifier] = indexes[key]
        return {
            'context': self._validation_context(
                result['records']
                + result.get('held', [])
                + [entry['record'] for entry in result['deferred']]
            ),
            'accepted': [r['id'] for r in result['records']],
            'held': [r['id'] for r in result.get('held', [])],
            'deferred': [
                {k: v for k, v in d.items() if k != 'record'}
                | {'id': d['record']['id']}
                for d in result['deferred']
            ],
            'warning_groups': groups,
            'diagnostics': diagnostics,
        }

    def _cached_group(self, records, cache):
        by_id = {r['id']: r for r in records}
        accepted = cache['accepted']
        held_ids = cache.get('held', [])
        deferred_ids = [d['id'] for d in cache['deferred']]
        if (
            len(by_id) != len(records)
            or len(set(accepted + deferred_ids + held_ids)) != len(records)
            or set(accepted + deferred_ids + held_ids) != set(by_id)
        ):
            raise I.InventoryError('INV-S01', 'Private Prüfzuordnung unvollständig')
        return {
            'records': [by_id[i] for i in accepted],
            'held': [by_id[i] for i in held_ids],
            'deferred': [
                {k: v for k, v in d.items() if k != 'id'} | {'record': by_id[d['id']]}
                for d in cache['deferred']
            ],
            'rejected': [],
            'diagnostics': {
                i: list(cache['warning_groups'][n])
                for i, n in cache['diagnostics'].items()
            },
        }

    def _generation(self, path, *, force_full=False):
        pointer, original_pointer = self._read_json(path)
        if pointer.get('storage_version') != 1:
            self.read_only = True
            raise I.InventoryError(
                'INV-E02', 'Neuere private Inventarversion – nicht überschreiben'
            )
        commit = pointer.get('commit_id', '')
        if not re.fullmatch(r'[0-9a-f]{32}', commit):
            raise I.InventoryError('INV-S01', 'Commit-ID ungültig')
        directory = self.directory / 'commits' / commit
        meta, meta_bytes = self._read_json(directory / 'metadata.json')
        if hashlib.sha256(meta_bytes).hexdigest() != pointer.get('metadata_sha256'):
            raise I.InventoryError('INV-T01', 'Private Metadaten-Prüfsumme abweichend')
        cache = meta.get('validated')
        trusted_pages = (
            not force_full
            and isinstance(cache, dict)
            and self._matching_cache_context(cache)
        )
        records = []
        for i, page in enumerate(meta.get('pages', [])):
            with (directory / f'part_{i + 1:06d}.json').open('rb') as stream:
                payload = stream.read(I.MAX_BYTES + 1)
            if len(payload) > I.MAX_BYTES:
                raise I.InventoryError('INV-E03', 'Private Seite über 16 MiB')
            if hashlib.sha256(payload).hexdigest() != page['sha256']:
                # Diagnose using the unchanged full import validator, then reject
                # even a structurally valid but unexpectedly changed page.
                I.validate_file(payload, catalog=self.catalog, build_ids=self.build_ids)
                raise I.InventoryError('INV-T01', 'Private Seiten-Prüfsumme abweichend')
            # Raw bytes are authenticated by the private generation metadata.
            # Imported files never enter this path; commit fully validated them.
            if trusted_pages:
                with getattr(self, 'validated_page_context', nullcontext)():
                    try:
                        doc = json.loads(payload)
                    except ValueError:
                        # Preserve valid very large integer tokens without changing
                        # the interpreter-wide digit limit or the import contract.
                        doc = json.loads(
                            payload,
                            object_pairs_hook=I._unique_pairs,
                            parse_float=I._no_float,
                            parse_constant=I._no_float,
                            parse_int=I.integer_token,
                        )
            else:
                doc = json.loads(
                    payload.decode('utf-8'),
                    object_pairs_hook=I._unique_pairs,
                    parse_float=I._no_float,
                    parse_constant=I._no_float,
                    parse_int=I.integer_token,
                )
            records.extend(doc['records'])
        # Relations span transport pages. Validate each once, then resolve
        # against all imported items, without a false per-page orphan failure.
        archives = meta.get('archived', [])
        cache = meta.get('validated')
        # trusted_pages already binds the checked metadata context to the
        # current schema, catalog and referenced-build presence. Each page hash
        # was verified above; _cached_group additionally checks exact ID coverage.
        # Do not rescan all records or hash the schema twice on this own-data path.
        if trusted_pages:
            result = self._cached_group(records, cache)
        else:
            # Full validation remains mandatory for legacy/changed contexts.
            result = self._validate_group(records, archived=archives)
            normalized = {
                r['id']: r for r in result['records'] + result.get('held', [])
            }
            normalized.update(
                {d['record']['id']: d['record'] for d in result['deferred']}
            )
            # Never cache raw pages if full validation had to normalize their
            # contents (e.g. mark a changed record or strip unknown fields).
            # A cache hit must return exactly the same records as a full load.
            unchanged = len(normalized) == len(records) and all(
                normalized.get(r.get('id')) == r for r in records
            )
            if (
                not force_full
                and path == self.path
                and not result['rejected']
                and unchanged
            ):
                self._upgrade = (directory, meta, original_pointer)
        if not isinstance(archives, list) or any(
            not isinstance(v, str) for v in archives
        ):
            raise I.InventoryError('INV-S01', 'Archiv-Metadaten ungültig')
        receipts = {}
        try:
            for i, page in enumerate(meta.get('stamp_equivalent_pages', [])):
                value, raw = self._read_json(directory / f'stamp_{i + 1:06d}.json')
                if hashlib.sha256(raw).hexdigest() != page['sha256'] or not isinstance(
                    value, dict
                ):
                    raise ValueError('Receipt integrity')
                receipts.update(value)
        except OSError, ValueError, TypeError, KeyError:
            # Optional warning evidence cannot block inventory or calculations.
            receipts = {}
        self._stamp_equivalents = (
            {
                key.lower(): value.lower()
                for key, value in receipts.items()
                if isinstance(key, str)
                and isinstance(value, str)
                and re.fullmatch(r'[0-9a-fA-F]{64}', key)
                and re.fullmatch(r'[0-9a-fA-F]{64}', value)
            }
            if isinstance(receipts, dict)
            else {}
        )
        return result, set(archives)

    def _validate_group(
        self, records, *, archived=(), control=None, _record_validator=None, _pages=None
    ):
        # Per-page raw/size validation is mandatory, but relation resolution
        # uses the complete private generation (not a single export chunk).
        items = [r for r in records if r.get('record_type') != 'ASSIGNMENT']
        results = {'records': [], 'rejected': [], 'deferred': [], 'diagnostics': {}}
        own_held = {canonical(r) for r in self.held}

        def private_validator(raw, *, catalog):
            if _record_validator is not None and canonical(raw) not in own_held:
                return _record_validator(raw, catalog=catalog)
            # Only the private generation path opts in. Imports keep the strict
            # validator. All structural, numeric, checksum and relation checks
            # remain active; only absent identity facts can be held inactive.
            return I.validate_record(raw, catalog=catalog, _own_unknown_ids=True)

        pages = (
            _pages
            if _pages is not None
            else I.export_chunks(records, data_stamp(self.catalog), self.app_version)
        )
        for payload in pages:
            result = I.validate_file(
                payload,
                catalog=self.catalog,
                existing=items,
                build_ids=self.build_ids,
                archived=archived,
                control=control,
                _record_validator=private_validator,
            )
            for key in ('records', 'rejected', 'deferred'):
                results[key].extend(result[key])
            results['diagnostics'].update(result['diagnostics'])
        # Detect cross-page assignment conflicts as well as local conflicts.
        assignments = [
            r
            for r in records
            if r.get('record_type') == 'ASSIGNMENT' and r['id'] not in archived
        ]
        invalid = {}
        equipped = {}
        planned = {}
        for row in assignments:
            key = row.get('item_id')
            groups = equipped if row.get('relationship') == 'EQUIPPED' else planned
            if groups is planned:
                key = (key, I.fact_value(row.get('build_id')))
            groups.setdefault(key, []).append(row['id'])
        for groups, code in [(equipped, 'INV-R01'), (planned, 'INV-R02')]:
            for ids in groups.values():
                if len(set(ids)) > 1:
                    invalid.update({identifier: code for identifier in ids})
        keep = []
        for row in results['records']:
            if row['id'] in invalid:
                results['deferred'].append(
                    {
                        'record': row,
                        'code': invalid[row['id']],
                        'reason': 'Zuordnungskonflikt über Dateigrenzen; Stück bleibt erhalten',
                    }
                )
            else:
                keep.append(row)
        results['records'] = keep
        held_ids = {
            identifier
            for identifier, warnings in results['diagnostics'].items()
            if any(w['code'] == 'INV-R07' for w in warnings)
        }
        held_ids.update(
            r['id']
            for r in records
            if r.get('record_type') == 'ASSIGNMENT' and r.get('item_id') in held_ids
        )
        originals = {r['id']: r for r in records}
        results['held'] = []

        def hold(row):
            original = originals[row['id']]
            # Valid newer records remain byte-equivalent canonical JSON, with
            # no normalization or re-stamping. Changed checksums follow the
            # existing modified-record handling instead of being blessed.
            return deepcopy(
                original if original.get('checksum') == I.checksum(original) else row
            )

        results['held'].extend(
            hold(row) for row in results['records'] if row['id'] in held_ids
        )
        results['records'] = [
            row for row in results['records'] if row['id'] not in held_ids
        ]
        results['held'].extend(
            hold(d['record'])
            for d in results['deferred']
            if d['record']['id'] in held_ids
        )
        results['deferred'] = [
            d for d in results['deferred'] if d['record']['id'] not in held_ids
        ]
        return results

    def load(self):
        if not self.path.exists():
            return self
        try:
            result, archived = self._generation(self.path)
        except (ValueError, OSError, KeyError, TypeError) as error:
            self._upgrade = None
            self.notices.append('Inventar nicht geladen: ' + str(error))
            if self.read_only:
                return self
            backup = self.path.with_suffix('.json.bak')
            if not backup.exists():
                self.read_only = True
                return self
            try:
                result, archived = self._generation(backup, force_full=True)
                self.notices.append(
                    'Inventar-Sicherung geladen; beschädigter Zeiger bleibt erhalten'
                )
                preserved = self.path.with_name(
                    'inventory.corrupt.' + uuid.uuid4().hex + '.json'
                )
                preserved.write_bytes(self.path.read_bytes())
            except (ValueError, OSError, KeyError, TypeError) as error:
                self.notices.append('Inventar-Sicherung nicht geladen: ' + str(error))
                self.read_only = True
                return self
        self.held = result.get('held', [])
        self.records = result['records']
        self.diagnostics = result['diagnostics']
        self.deferred = result['deferred']
        self.archived = archived
        self.notices.extend(r['reason'] for r in result['rejected'])
        if self._upgrade is not None:
            try:
                self._install_checked_cache(result)
            except (OSError, ValueError, KeyError) as error:
                self.notices.append('Prüf-Cache nicht gespeichert: ' + str(error))
        return self

    def _install_checked_cache(self, result):
        source, meta, original_pointer = self._upgrade
        self._upgrade = None
        updated = {**meta, 'validated': self._validation_cache(result)}
        meta_bytes = canonical(updated)
        if len(meta_bytes) > I.MAX_BYTES:
            return  # Optional cache must never impose a new data limit.
        generation = uuid.uuid4().hex
        target = self.directory / 'commits' / generation
        target.mkdir(parents=True, exist_ok=False)
        for i, page in enumerate(meta['pages']):
            name = f'part_{i + 1:06d}.json'
            payload = (source / name).read_bytes()
            if hashlib.sha256(payload).hexdigest() != page['sha256']:
                raise I.InventoryError(
                    'INV-T01', 'Seite während Cache-Aufbau verändert'
                )
            atomic_write(target / name, payload)  # Byte-identical user payload.
        for i, page in enumerate(meta.get('stamp_equivalent_pages', [])):
            name = f'stamp_{i + 1:06d}.json'
            payload = (source / name).read_bytes()
            if hashlib.sha256(payload).hexdigest() != page['sha256']:
                raise I.InventoryError(
                    'INV-T01', 'Datenstandnachweis während Cache-Aufbau verändert'
                )
            atomic_write(target / name, payload)
        atomic_write(target / 'metadata.json', meta_bytes)
        if self.path.read_bytes() != original_pointer:
            raise I.InventoryError('INV-T01', 'Inventar während Cache-Aufbau verändert')
        pointer = canonical(
            {
                'storage_version': 1,
                'commit_id': generation,
                'metadata_sha256': hashlib.sha256(meta_bytes).hexdigest(),
            }
        )
        atomic_write(self.path, pointer)  # Previous generation retained via .bak.

    def commit(
        self,
        *,
        records=None,
        deferred=None,
        archived=None,
        control=None,
        _record_validator=None,
        _stamp_equivalents=None,
    ):
        if self.read_only:
            raise I.InventoryError(
                'INV-E02',
                'Inventardatei bleibt unverändert; neuere oder ungesicherte Datei',
            )
        rows = deepcopy(self.records if records is None else records)
        waiting = deepcopy(self.deferred if deferred is None else deferred)
        tombstones = set(self.archived if archived is None else archived)
        all_rows = rows + [r['record'] for r in waiting] + deepcopy(self.held)
        if len({r['id'] for r in all_rows}) != len(all_rows):
            raise I.InventoryError(
                'INV-I01', 'Doppelte Datensatz-ID in lokalem Inventar'
            )
        # These exact bounded transport bytes are both fully checked and saved;
        # do not serialize every record a second time after validation.
        pages = I.export_chunks(all_rows, data_stamp(self.catalog), self.app_version)
        result = self._validate_group(
            all_rows,
            archived=tombstones,
            control=control,
            _record_validator=_record_validator,
            _pages=pages,
        )
        if result['rejected']:
            raise I.InventoryError(
                result['rejected'][0]['code'], result['rejected'][0]['reason']
            )
        if control:
            control.phase(2, 2, 'Bereite Speicherung vor')
        generation = uuid.uuid4().hex
        directory = self.directory / 'commits' / generation
        directory.mkdir(parents=True, exist_ok=False)
        digests = []
        for i, payload in enumerate(pages):
            atomic_write(directory / f'part_{i + 1:06d}.json', payload)
            digests.append({'sha256': hashlib.sha256(payload).hexdigest()})
        receipts = (
            self._stamp_equivalents
            if _stamp_equivalents is None
            else _stamp_equivalents
        )
        receipt_pages = []
        keys = sorted(receipts)
        for start in range(0, len(keys), 512):
            payload = canonical(
                {key: receipts[key] for key in keys[start : start + 512]}
            )
            atomic_write(
                directory / f'stamp_{len(receipt_pages) + 1:06d}.json', payload
            )
            receipt_pages.append({'sha256': hashlib.sha256(payload).hexdigest()})
        meta = canonical(
            {
                'pages': digests,
                'archived': sorted(tombstones),
                'validated': self._validation_cache(result),
                'stamp_equivalent_pages': receipt_pages,
            }
        )
        if len(meta) > I.MAX_BYTES:
            # Cache is optional: never impose a new total-inventory cap.
            meta = canonical(
                {
                    'pages': digests,
                    'archived': sorted(tombstones),
                    'stamp_equivalent_pages': receipt_pages,
                }
            )
        atomic_write(directory / 'metadata.json', meta)
        pointer = canonical(
            {
                'storage_version': 1,
                'commit_id': generation,
                'metadata_sha256': hashlib.sha256(meta).hexdigest(),
            }
        )
        if control:
            control.before_commit()
        atomic_write(self.path, pointer)
        if _stamp_equivalents is not None:
            self._stamp_equivalents = deepcopy(_stamp_equivalents)
        self.held = result.get('held', [])
        self.records = result['records']
        self.diagnostics = result['diagnostics']
        self.deferred = result['deferred']
        self.archived = tombstones
        return result

    def put(self, record, *, edited=False):
        old = next((r for r in self.all_records() if r['id'] == record['id']), None)
        value = deepcopy(record)
        if old is not None:
            value['data_stamp'] = deepcopy(old['data_stamp'])
            value['modified'] = False if edited else old['modified']
        value['updated_utc'] = utc_now()
        value = seal(value)
        checked, warnings = I.validate_record(value, catalog=self.catalog)
        result = self.commit(
            records=[r for r in self.records if r['id'] != checked['id']] + [checked],
            deferred=[r for r in self.deferred if r['record']['id'] != checked['id']],
        )
        warnings = result['diagnostics'].get(checked['id'], warnings)
        warnings += [
            {'code': r['code'], 'message': r['reason'], 'path': '$'}
            for r in result['deferred']
            if r['record']['id'] == checked['id']
        ]
        return checked, warnings

    @staticmethod
    def value_fingerprint(record):
        body = {
            k: v
            for k, v in record.items()
            if k not in ('checksum', 'updated_utc', 'data_stamp')
        }
        return hashlib.sha256(canonical(body)).hexdigest()

    def checksum_matches(self, previous, record):
        return previous == record['checksum'] or self._stamp_equivalents.get(
            str(previous).lower()
        ) == self.value_fingerprint(record)

    def _adopt_stamps(self, identifiers, *, confirmed=False):
        if not confirmed:
            raise I.InventoryError(
                'INV-T03', 'Datenstandübernahme ausdrücklich bestätigen'
            )
        rows = deepcopy(self.records)
        waiting = deepcopy(self.deferred)
        receipts = deepcopy(self._stamp_equivalents)
        count = 0
        stamp = data_stamp(self.catalog)
        now = utc_now()
        for record in rows + [d['record'] for d in waiting]:
            if record['id'] not in identifiers or is_current_stamp(
                self.catalog, record['data_stamp']
            ):
                continue
            old = deepcopy(record)
            fingerprint = self.value_fingerprint(old)
            record['data_stamp'] = deepcopy(stamp)
            record['updated_utc'] = now
            record.update(seal(record))
            assert self.value_fingerprint(record) == fingerprint
            receipts[old['checksum']] = fingerprint
            count += 1
        if count:
            self.commit(records=rows, deferred=waiting, _stamp_equivalents=receipts)
        return count

    def adopt_data_stamp(self, identifier, *, confirmed=False):
        if not any(r['id'] == identifier for r in self.all_records()):
            raise I.InventoryError('INV-R03', 'Stück fehlt')
        return self._adopt_stamps({identifier}, confirmed=confirmed)

    def different_stamp_count(self):
        stamp = data_stamp(self.catalog)
        return sum(
            not is_current_stamp(self.catalog, record['data_stamp'])
            for record in self.all_records()
        )

    def adopt_all_data_stamps(self, *, confirmed=False):
        return self._adopt_stamps(
            {r['id'] for r in self.all_records()}, confirmed=confirmed
        )

    def archive(self, identifier):
        if not any(r['id'] == identifier for r in self.all_records()):
            raise I.InventoryError('INV-R03', 'Stück fehlt')
        self.commit(archived=self.archived | {identifier})

    def restore(self, identifier):
        self.commit(archived=self.archived - {identifier})

    def hard_delete(
        self, identifier, *, confirmed=False, acknowledged_refs=(), references=()
    ):
        if not confirmed or set(acknowledged_refs) != set(references):
            raise I.InventoryError(
                'INV-R03', 'Endgültiges Löschen mit betroffenen Vergleichen bestätigen'
            )
        self.commit(
            records=[r for r in self.records if r['id'] != identifier],
            archived=self.archived | {identifier},
        )

    def newer_count(self):
        return len(self.held)

    def all_records(self):
        return self.records + [r['record'] for r in self.deferred]

    def export(self, record_type=None):
        active = [
            r
            for r in self.all_records()
            if r['id'] not in self.archived
            and (r['record_type'] != 'ASSIGNMENT' or r['item_id'] not in self.archived)
        ]
        ids = {
            r['id']
            for r in active
            if record_type is None or r['record_type'] == record_type
        }
        rows = [
            r
            for r in active
            if r['id'] in ids
            or r['record_type'] == 'ASSIGNMENT'
            and r['item_id'] in ids
        ]
        return I.export_chunks(rows, data_stamp(self.catalog), self.app_version)

    def plan_import(self, payload, *, control=None):
        # This memo is private to this operation, never supplied by a payload.
        # Only exact normalized bytes validated in this plan may be reused.
        if control:
            control.phase(1, 2, 'Prüfe Stücke')
        memo = {}
        context = canonical(self.catalog)
        self._import_validation = None

        def remember(raw, *, catalog):
            if control:
                control.counted_record()
            record, warnings = I.validate_record(raw, catalog=catalog)
            encoded = canonical(record)
            memo[encoded] = deepcopy(
                (
                    record,
                    I.normalized_record_warnings(record, warnings, encoded=encoded),
                )
            )
            return record, warnings

        result = I.validate_file(
            payload,
            catalog=self.catalog,
            existing=self.records,
            build_ids=self.build_ids,
            control=control,
            _record_validator=remember,
        )
        old = {r['id']: r for r in self.all_records()}
        additions, conflicts, summary = [], [], []
        for row in result['records'] + [d['record'] for d in result['deferred']]:
            if control:
                control.check()
            existing = old.get(row['id'])
            if existing is None:
                additions.append(row)
            elif I.semantic_content(existing) == I.semantic_content(row):
                summary.append(
                    {
                        'id': row['id'],
                        'result': 'übersprungen',
                        'reason': 'Identisches Stück',
                    }
                )
            else:
                conflicts.append({'existing': existing, 'incoming': row})
        plan = {
            **result,
            'additions': additions,
            'conflicts': conflicts,
            'summary': summary,
        }
        self._import_validation = (plan, context, memo)
        return plan

    def apply_import(self, plan, choices, *, control=None):
        rows = deepcopy(self.all_records())
        rows.extend(deepcopy(plan['additions']))
        summary = deepcopy(plan['summary'])
        remap = {}
        for conflict in plan['conflicts']:
            incoming = deepcopy(conflict['incoming'])
            identifier = incoming['id']
            choice = choices.get(identifier)
            if choice not in ('replace', 'copy', 'skip'):
                raise I.InventoryError(
                    'INV-I02',
                    'Für jeden Konflikt ausdrücklich ersetzen, kopieren oder überspringen wählen',
                )
            if choice == 'replace':
                rows = [r for r in rows if r['id'] != identifier] + [incoming]
            elif choice == 'copy':
                incoming['id'] = str(uuid.uuid4())
                remap[identifier] = incoming['id']
                rows.append(seal(incoming))
            summary.append(
                {
                    'id': identifier,
                    'result': choice,
                    'stored_id': incoming['id'],
                    'reason': 'Ausdrückliche Konfliktentscheidung',
                }
            )
        if remap:
            # Only incoming references follow an explicit incoming copy.
            incoming_ids = {r['id'] for r in plan['additions']}
            rows = [
                seal({**r, 'item_id': remap[r['item_id']]})
                if r['record_type'] == 'ASSIGNMENT'
                and r['id'] in incoming_ids
                and r['item_id'] in remap
                else r
                for r in rows
            ]
        validation = self._import_validation
        self._import_validation = None  # One-shot; never retain across imports.
        if control:
            control.check()
        if rows == self.all_records():
            if control:
                control.finish_unchanged()
            return summary  # No directory, pointer, .bak or fake commit stage.

        memo = {}
        if (
            validation
            and validation[0] is plan
            and validation[1] == canonical(self.catalog)
        ):
            memo = validation[2]

        def reuse(raw, *, catalog):
            value = memo.get(canonical(raw))
            if value is not None:
                if control:
                    control.counted_record(reused=True)
                return deepcopy(value)
            # Changed/copy/remapped/unrelated records are fully validated.
            if control:
                control.counted_record()
            return I.validate_record(raw, catalog=catalog)

        if control:
            control.phase(2, 2, 'Gleiche Bestand ab')
        # Header/size/duplicates and all group relations are still evaluated on
        # the final merged generation. Only exact per-record work is reused.
        self.commit(records=rows, deferred=[], control=control, _record_validator=reuse)
        return summary
