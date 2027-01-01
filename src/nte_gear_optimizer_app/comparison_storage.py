"""Offline comparison format and atomic app-private storage (no Kivy).

Canonical record checksum excludes only checksum itself, sorts keys, uses
separators (',', ':'), ensure_ascii=False, UTF-8, no BOM/newline. Numbers in
state are canonical decimal strings or null. input_status preserves missing,
empty, unknown and invalid input separately. Results never cross this boundary.
"""

from .data_stamps import is_current_stamp

from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import re
import uuid

from .numeric_domains import NUMERIC_FIELDS, negative_policy
from .viewmodel import normalize, ark_level_hint

FORMAT_VERSION = 3
CONTENT_TYPE = 'NTE_COMPARISONS'
MAX_BYTES = 5 * 1024 * 1024
MAX_RECORDS = 1000
MAX_DEPTH = 20
MAX_NUMBER_LENGTH = 120
STATE_KEYS = {
    'character_id',
    'ark_id',
    'ark_level',
    'profile_id',
    'branch_id',
    'overrides',
    'current',
    'item_x',
    'item_y',
    'white_panel_base',
    'step',
    'input_status',
}
from nte_gear_optimizer.models.profile_state import DOMAINS as OVERRIDE_DOMAINS


class StorageError(ValueError):
    pass


class FutureFormat(StorageError):
    pass


def canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(',', ':'),
        ensure_ascii=False,
        allow_nan=False,
    ).encode('utf-8')


def checksum(record):
    return hashlib.sha256(
        canonical({k: v for k, v in record.items() if k != 'checksum'})
    ).hexdigest()


def seal(record):
    result = deepcopy(record)
    result['checksum'] = checksum(result)
    return result


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec='microseconds')


def data_stamp(catalog):
    return {
        'package_id': catalog.get('PackageID') or 'NTE_PATCH_' + catalog['Patch'],
        'package_sha256': catalog['PayloadSHA256'],
    }


def _numeric(raw, group, field):
    if raw is None:
        return None, {'kind': 'UNKNOWN'}
    if raw == '':
        return None, {'kind': 'EMPTY'}
    try:
        if not isinstance(raw, str) or len(raw) > MAX_NUMBER_LENGTH:
            raise ValueError('input too long')
        parsed = normalize(raw)
        if (
            parsed is not None
            and Decimal(parsed) < 0
            and negative_policy(group, field) == 'NO'
        ):
            raise ValueError('negative')
        return parsed, {'kind': 'VALUE'}
    except ValueError:
        return None, {'kind': 'INVALID', 'raw': str(raw)}


def snapshot(vm):
    state = {
        k: deepcopy(getattr(vm, k))
        for k in (
            'character_id',
            'ark_id',
            'profile_id',
            'branch_id',
            'overrides',
            'step',
        )
    }
    statuses = {}
    for attr, group in [('current', 'current'), ('item_x', 'x'), ('item_y', 'y')]:
        values = {}
        for field, raw in getattr(vm, attr).items():
            values[field], statuses[attr + '.' + field] = _numeric(raw, group, field)
        state[attr] = values
    state['white_panel_base'], statuses['white_panel_base'] = _numeric(
        vm.white_panel_base, 'white', 'WhitePanelBase'
    )
    level = vm.ark_level
    if level == '' and getattr(vm, '_storage_unknown_level', False):
        level = None
    if level is None:
        state['ark_level'], statuses['ark_level'] = None, {'kind': 'UNKNOWN'}
    elif level == '':
        state['ark_level'], statuses['ark_level'] = None, {'kind': 'EMPTY'}
    elif ark_level_hint(level):
        state['ark_level'], statuses['ark_level'] = (
            None,
            {'kind': 'INVALID', 'raw': level},
        )
    else:
        state['ark_level'], statuses['ark_level'] = str(int(level)), {'kind': 'VALUE'}
    state['input_status'] = statuses
    return state


def restore(vm, state):
    # Validate before assigning anything: an invalid record cannot partly
    # replace the current input or accidentally reuse a previous result.
    state, _ = validate_state(state, vm.catalog)
    for key in (
        'character_id',
        'ark_id',
        'profile_id',
        'branch_id',
        'overrides',
        'step',
    ):
        setattr(vm, key, deepcopy(state[key]))

    def raw(path, value):
        status = state['input_status'][path]
        return {'EMPTY': '', 'UNKNOWN': None, 'INVALID': status.get('raw')}.get(
            status['kind'], value
        )

    for attr in ('current', 'item_x', 'item_y'):
        setattr(vm, attr, {k: raw(attr + '.' + k, v) for k, v in state[attr].items()})
    vm.white_panel_base = raw('white_panel_base', state['white_panel_base'])
    vm.ark_level = raw('ark_level', state['ark_level'])
    # Existing Ark-level helpers expect text; explicit unknown is retained in
    # saved metadata by the controller, while the level UI displays it empty.
    vm._storage_unknown_level = vm.ark_level is None
    if vm.ark_level is None:
        vm.ark_level = ''
    vm.last_result = None


def _stamp(value):
    if not isinstance(value, dict) or set(value) != {'package_id', 'package_sha256'}:
        raise StorageError('Datenstand fehlt oder ist ungültig')
    if (
        not isinstance(value['package_id'], str)
        or not 1 <= len(value['package_id']) <= 100
    ):
        raise StorageError('Paket-ID ungültig')
    if not isinstance(value['package_sha256'], str) or not re.fullmatch(
        r'[A-Fa-f0-9]{64}', value['package_sha256']
    ):
        raise StorageError('Paket-Hash ungültig')


def validate_state(value, catalog, *, _own_unknown_ids=False):
    if not isinstance(value, dict) or not STATE_KEYS <= value.keys():
        raise StorageError('Zustand unvollständig')
    ignored = sorted(set(value) - STATE_KEYS)
    value = deepcopy({k: value[k] for k in STATE_KEYS})
    for key, table, column in [
        ('character_id', 'Characters', 'CharacterID'),
        ('ark_id', 'Arks', 'ArkID'),
        ('profile_id', 'Profiles', 'BuildProfileID'),
        ('branch_id', 'Branches', 'ComparisonBranchID'),
    ]:
        identifier = value[key]
        if identifier is not None and (
            not isinstance(identifier, str)
            or (
                not _own_unknown_ids
                and not any(row[column] == identifier for row in catalog[table])
            )
        ):
            raise StorageError('Unbekannte ID: ' + key)
    profile = next(
        (r for r in catalog['Profiles'] if r['BuildProfileID'] == value['profile_id']),
        None,
    )
    if profile and profile['CharacterID'] != value['character_id']:
        raise StorageError('Profil passt nicht zum Charakter')
    branch = next(
        (
            r
            for r in catalog['Branches']
            if r['ComparisonBranchID'] == value['branch_id']
        ),
        None,
    )
    if branch and branch['BuildProfileID'] != value['profile_id']:
        raise StorageError('Zweig passt nicht zum Profil')
    if type(value['step']) is not int or not 0 <= value['step'] <= 3:
        raise StorageError('Schritt ungültig')
    overrides = value['overrides']
    if not isinstance(overrides, dict):
        raise StorageError('Overrides ungültig')
    ignored.extend('overrides.' + k for k in overrides if k not in OVERRIDE_DOMAINS)
    overrides = {k: v for k, v in overrides.items() if k in OVERRIDE_DOMAINS}
    value['overrides'] = overrides
    for key, entry in overrides.items():
        # Cycle domain is sourced from the actual core contract below, not UI labels.
        if not isinstance(entry, str) or entry not in OVERRIDE_DOMAINS[key]:
            raise StorageError('Override ungültig: ' + key)
    statuses = value['input_status']
    if not isinstance(statuses, dict):
        raise StorageError('Eingabestatus ungültig')
    numeric = {}
    for attr, group in [('current', 'current'), ('item_x', 'x'), ('item_y', 'y')]:
        if not isinstance(value[attr], dict):
            raise StorageError('Zahlenfelder ungültig')
        ignored.extend(attr + '.' + k for k in value[attr] if k not in NUMERIC_FIELDS)
        value[attr] = {k: v for k, v in value[attr].items() if k in NUMERIC_FIELDS}
        for key, n in value[attr].items():
            if group == 'current' and key == 'ScalingPercentPP':
                raise StorageError('Kein aktueller Teil-Prozentwert')
            numeric[attr + '.' + key] = (n, group, key)
    numeric['white_panel_base'] = (value['white_panel_base'], 'white', 'WhitePanelBase')
    numeric['ark_level'] = (value['ark_level'], 'level', 'ArkLevel')
    ignored.extend('input_status.' + k for k in statuses if k not in numeric)
    statuses = {k: v for k, v in statuses.items() if k in numeric}
    value['input_status'] = statuses
    if set(statuses) != set(numeric):
        raise StorageError('Eingabestatus unvollständig')
    for path, (n, group, field) in numeric.items():
        status = statuses[path]
        if (
            not isinstance(status, dict)
            or not isinstance(status.get('kind'), str)
            or status.get('kind') not in {'VALUE', 'EMPTY', 'UNKNOWN', 'INVALID'}
        ):
            raise StorageError('Eingabestatus ungültig: ' + path)
        if status['kind'] == 'VALUE':
            if not isinstance(n, str) or len(n) > MAX_NUMBER_LENGTH:
                raise StorageError('Nur kanonische Dezimalstrings: ' + path)
            parsed, parsed_status = _numeric(n, group, field)
            if parsed_status['kind'] != 'VALUE' or parsed != n:
                raise StorageError('Zahl außerhalb des Vertrags: ' + path)
            if group == 'level' and ark_level_hint(n):
                raise StorageError('Ark-Level außerhalb 1 bis 80')
        elif n is not None:
            raise StorageError('Fehlender Wert muss null sein: ' + path)
        if status['kind'] == 'INVALID':
            raw = status.get('raw')
            if not isinstance(raw, str) or len(raw) > MAX_BYTES:
                raise StorageError('Ungültiger Eingabetext')
            parsed, raw_status = _numeric(raw, group, field)
            invalid = (
                ark_level_hint(raw)
                if group == 'level'
                else raw_status['kind'] == 'INVALID'
            )
            if not invalid:
                raise StorageError('Falscher INVALID-Status')
        allowed = ('kind', 'raw') if status['kind'] == 'INVALID' else ('kind',)
        ignored.extend(
            'input_status.' + path + '.' + k for k in status if k not in allowed
        )
        statuses[path] = {k: status[k] for k in allowed if k in status}
    return value, ignored


def make_record(vm, name, stamp, *, identifier=None, now=None):
    name = clean_name(name)
    return seal(
        {
            'format_version': FORMAT_VERSION,
            'id': identifier or uuid.uuid4().hex,
            'name': name,
            'data_stamp': stamp,
            'updated_utc': now or utc_now(),
            'state': snapshot(vm),
            'modified': False,
        }
    )


def clean_name(name):
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 40:
        raise StorageError('Name muss 1 bis 40 Zeichen haben')
    if any(ord(c) < 32 for c in name):
        raise StorageError('Name enthält Steuerzeichen')
    return name.strip()


def inventory_refs(value):
    """Optional v3 links are input provenance, never calculation authority."""
    if not isinstance(value, dict) or set(value) - {'x', 'y'}:
        raise StorageError('Inventarbezüge ungültig')
    result = {}
    for slot, ref in value.items():
        if not isinstance(ref, dict) or set(ref) != {
            'item_id',
            'item_checksum',
            'data_stamp',
            'input_snapshot',
        }:
            raise StorageError('Inventarbezug unvollständig')
        try:
            identity = uuid.UUID(ref['item_id'])
            if identity.version != 4 or str(identity) != ref['item_id']:
                raise ValueError()
        except ValueError, TypeError, AttributeError:
            raise StorageError('Inventar-ID ungültig') from None
        if not isinstance(ref['item_checksum'], str) or not re.fullmatch(
            '[0-9a-f]{64}', ref['item_checksum']
        ):
            raise StorageError('Inventar-Prüfsumme ungültig')
        _stamp(ref['data_stamp'])
        inputs = ref['input_snapshot']
        if not isinstance(inputs, dict) or set(inputs) - set(NUMERIC_FIELDS):
            raise StorageError('Inventar-Eingabeschnappschuss ungültig')
        for field, n in inputs.items():
            if n is None:
                continue
            parsed, status = _numeric(n, slot, field)
            if status['kind'] != 'VALUE' or parsed != n:
                raise StorageError('Inventar-Eingabewert ungültig')
        result[slot] = deepcopy(ref)
    return result


def validate_record(record, catalog, *, _own_unknown_ids=False):
    ensure_utf8_strings(record)
    if has_noncanonical_number(record):
        raise StorageError('JSON-Zahl ungültig; Dezimalstring erforderlich')
    if not isinstance(record, dict):
        raise StorageError('Datensatz ist kein Objekt')
    version = record.get('format_version')
    if type(version) is not int or version not in (1, 2, FORMAT_VERSION):
        if type(version) is int and version > FORMAT_VERSION:
            raise FutureFormat('Neuere Datensatzversion – bitte App aktualisieren')
        raise StorageError('Datensatzversion unbekannt')
    required = {
        'format_version',
        'id',
        'name',
        'data_stamp',
        'updated_utc',
        'state',
        'modified',
        'checksum',
    }
    if not required <= record.keys():
        raise StorageError('Datensatz unvollständig')
    if not isinstance(record['checksum'], str) or len(record['checksum']) > 256:
        raise StorageError('Prüfsumme muss Text sein')
    modified = record['checksum'].lower() != checksum(record)
    if type(record['modified']) is not bool:
        raise StorageError('Markierung ungültig')
    if not isinstance(record['id'], str) or not re.fullmatch(
        r'[a-zA-Z0-9_-]{1,80}', record['id']
    ):
        raise StorageError('Datensatz-ID ungültig')
    name = clean_name(record['name'])
    _stamp(record['data_stamp'])
    try:
        dt = datetime.fromisoformat(record['updated_utc'])
        if dt.utcoffset() is None or dt.utcoffset().total_seconds() != 0:
            raise ValueError('UTC required')
    except ValueError, TypeError:
        raise StorageError('UTC-Zeitstempel ungültig') from None
    state, ignored = validate_state(
        record['state'], catalog, _own_unknown_ids=_own_unknown_ids
    )
    result = {k: deepcopy(record[k]) for k in required}
    result.update(
        name=name,
        state=state,
        modified=modified or record['modified'],
        format_version=FORMAT_VERSION,
    )
    optional = set()
    if version == 3 and 'inventory_refs' in record:
        optional.add('inventory_refs')
        try:
            result['inventory_refs'] = inventory_refs(record['inventory_refs'])
        except StorageError as error:
            ignored.append(
                'inventory_refs: ' + str(error) + '; manuelle Eingaben bleiben erhalten'
            )
    ignored += sorted(set(record) - required - optional)
    # v1/v2 migration: same input contract, normalized v3 canonical envelope. Never
    # infer IDs or calculated values. v1 is an explicitly defined predecessor,
    # not a claim of compatibility with an old released app export.
    return seal(result), ignored


def envelope(records, stamp, app_version, *, current=None):
    return {
        'format_version': FORMAT_VERSION,
        'content_type': CONTENT_TYPE,
        'app_version': app_version,
        'data_stamp': stamp,
        'records': records,
        'current': current,
    }


class NonCanonicalNumber:
    """Retain an invalid JSON numeric token, without creating a float.

    Validation rejects only its containing record. Other valid comparisons
    in the same file remain importable (Arbeitsweise 13).
    """

    def __init__(self, token):
        self.token = token


def _no_float(token):
    return NonCanonicalNumber(token)


def has_noncanonical_number(value):
    if isinstance(value, NonCanonicalNumber):
        return True
    if isinstance(value, dict):
        return any(has_noncanonical_number(v) for v in value.values())
    if isinstance(value, list):
        return any(has_noncanonical_number(v) for v in value)
    return False


def ensure_utf8_strings(value):
    if isinstance(value, str):
        try:
            value.encode('utf-8')
        except UnicodeError:
            raise StorageError('Ungültiger Unicode-Text im Datensatz') from None
    elif isinstance(value, dict):
        for key, child in value.items():
            ensure_utf8_strings(key)
            ensure_utf8_strings(child)
    elif isinstance(value, list):
        for child in value:
            ensure_utf8_strings(child)


def bounded_integer(token):
    # Header versions and steps are small integers. Oversized numeric tokens
    # are invalid in a comparison and never materialize an unbounded int.
    return int(token) if len(token) <= 10 else NonCanonicalNumber(token)


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise StorageError('Doppeltes JSON-Feld: ' + key)
        result[key] = value
    return result


def decode(payload):
    if len(payload) > MAX_BYTES:
        raise StorageError('Datei größer als 5 MB')
    try:
        value = json.loads(
            payload.decode('utf-8'),
            parse_float=_no_float,
            parse_int=bounded_integer,
            parse_constant=_no_float,
            object_pairs_hook=_unique_pairs,
        )

        def depth(v, level=0):
            if level > MAX_DEPTH:
                raise StorageError('JSON zu tief verschachtelt')
            if isinstance(v, dict):
                for child in v.values():
                    depth(child, level + 1)
            elif isinstance(v, list):
                for child in v:
                    depth(child, level + 1)

        depth(value)
    except (UnicodeError, RecursionError, json.JSONDecodeError) as error:
        raise StorageError('Ungültige JSON-Datei') from error
    if not isinstance(value, dict):
        raise StorageError('JSON-Kopf fehlt')
    version = value.get('format_version')
    kind = value.get('content_type')
    if kind is not None and kind != CONTENT_TYPE:
        raise StorageError(
            'Falsche Dateiart: Vergleichsdatei erforderlich, kein Inventar'
        )
    if version == FORMAT_VERSION and kind != CONTENT_TYPE:
        raise StorageError('Dateiart NTE_COMPARISONS fehlt')
    if type(version) is int and version > FORMAT_VERSION:
        raise FutureFormat('Neuere Dateiversion – Datei bleibt unverändert')
    if type(version) is not int or version not in (1, 2, FORMAT_VERSION):
        raise StorageError('Unbekannte Dateiversion')
    if not isinstance(value.get('app_version'), str) or len(value['app_version']) > 100:
        raise StorageError('App-Version fehlt')
    _stamp(value.get('data_stamp'))
    if (
        not isinstance(value.get('records'), list)
        or len(value['records']) > MAX_RECORDS
    ):
        raise StorageError('Zu viele oder ungültige Datensätze')
    return value


def available_name(name, records):
    occupied = {r['name'] for r in records}
    base, candidate, number = name, name, 2
    while candidate in occupied:
        suffix = f' ({number})'
        candidate = base[: 40 - len(suffix)] + suffix
        number += 1
    return candidate


def import_records(payload, catalog, existing=(), *, control=None):
    doc = decode(payload)
    names = {r['name'] for r in existing}
    records, rejected, notices, summary = [], [], [], []
    if set(doc) - {
        'format_version',
        'content_type',
        'app_version',
        'data_stamp',
        'records',
        'current',
    }:
        notices.append('Unbekannte Kopffelder ignoriert')
    for index, item in enumerate(doc['records']):
        if control:
            control.progress(index, len(doc['records']))
        try:
            if control:
                control.counted_record()
            record, ignored = validate_record(item, catalog)
            if any(
                v['kind'] == 'INVALID' for v in record['state']['input_status'].values()
            ):
                raise StorageError('Vergleich enthält ungültige Zahlenwerte')
            base, name, n = record['name'], record['name'], 2
            while name in names:
                suffix = f' ({n})'
                name = base[: 40 - len(suffix)] + suffix
                n += 1
            names.add(name)
            record['id'] = uuid.uuid4().hex
            record['name'] = name
            if not is_current_stamp(catalog, record['data_stamp']):
                notices.append(name + ': anderer Datenstand – neu berechnet, vorläufig')
            if ignored:
                notices.append(name + ': Zusatzfelder ignoriert: ' + ', '.join(ignored))
            records.append(seal(record))
            summary.append(
                {
                    'name': name,
                    'result': 'markiert' if record['modified'] else 'übernommen',
                    'reason': 'Prüfsumme abweichend oder bereits als verändert markiert'
                    if record['modified']
                    else 'Gültiger Vergleich',
                }
            )
        except StorageError as error:
            rejected.append({'index': index, 'reason': str(error)})
            summary.append(
                {
                    'name': str(item.get('name', f'Datensatz {index + 1}'))
                    if isinstance(item, dict)
                    else f'Datensatz {index + 1}',
                    'result': 'abgewiesen',
                    'reason': str(error),
                }
            )
    if control:
        control.progress(len(doc['records']), len(doc['records']))
    return {
        'records': records,
        'rejected': rejected,
        'notices': notices,
        'marked': sum(r['modified'] for r in records),
        'summary': summary,
    }


def read_limited(path):
    with Path(path).open('rb') as stream:
        payload = stream.read(MAX_BYTES + 1)
    if len(payload) > MAX_BYTES:
        raise StorageError('Datei größer als 5 MB')
    return payload


def atomic_write(path, payload):
    """Previous good bytes survive any failure before os.replace commit."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    with temporary.open('xb') as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    if path.exists():
        old = path.read_bytes()
        backup_tmp = path.with_name(path.name + '.' + uuid.uuid4().hex + '.bak.tmp')
        with backup_tmp.open('xb') as stream:
            stream.write(old)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(backup_tmp, path.with_suffix(path.suffix + '.bak'))
    os.replace(temporary, path)
    if os.name != 'nt':
        fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def unknown_state_ids(state, catalog):
    return [
        key
        for key, table, column in (
            ('character_id', 'Characters', 'CharacterID'),
            ('ark_id', 'Arks', 'ArkID'),
            ('profile_id', 'Profiles', 'BuildProfileID'),
            ('branch_id', 'Branches', 'ComparisonBranchID'),
        )
        if state.get(key) is not None
        and not any(row[column] == state[key] for row in catalog[table])
    ]


class ComparisonStore:
    def __init__(self, directory, catalog, app_version):
        self.path = Path(directory) / 'comparisons.json'
        self.settings_path = Path(directory) / 'settings.json'
        self.catalog, self.app_version = catalog, app_version
        self.records, self.current, self.notices = [], None, []
        self.held_records, self.held_current = [], None
        self.read_only = set()
        self.keep_screen_on = False
        self.game_names_language = 'de'

    def newer_count(self):
        return len(self.held_records) + (self.held_current is not None)

    def _read_recover(self, path, validator):
        if not path.exists():
            return None
        try:
            return validator(read_limited(path))
        except FutureFormat as error:
            self.read_only.add(path)
            self.notices.append(str(error))
            return None
        except (StorageError, OSError) as error:
            self.notices.append(path.name + ': ' + str(error))
            preserved = path.with_name(
                path.name
                + '.corrupt.'
                + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
            )
            try:
                path.rename(preserved)
            except OSError:
                self.read_only.add(path)
                self.notices.append(
                    'Beschädigte Datei konnte nicht gesichert werden; nicht überschrieben'
                )
                return None
            backup = path.with_suffix(path.suffix + '.bak')
            if backup.exists():
                try:
                    result = validator(read_limited(backup))
                    self.notices.append('Sicherung geladen: ' + backup.name)
                    return result
                except FutureFormat as error:
                    self.read_only.add(path)
                    self.notices.append(
                        'Neuere Sicherung bleibt unverändert: ' + str(error)
                    )
                except (StorageError, OSError) as error:
                    self.notices.append('Sicherung nicht geladen: ' + str(error))
            self.notices.append('Leer gestartet; beschädigte Datei bleibt erhalten')
            return None

    def load(self):
        doc = self._read_recover(self.path, decode)
        if doc:
            ids, names = set(), set()
            for item in doc['records']:
                try:
                    record, ignored = validate_record(
                        item, self.catalog, _own_unknown_ids=True
                    )
                    if record['id'] in ids or record['name'] in names:
                        record = deepcopy(record)
                        if record['id'] in ids:
                            record['id'] = uuid.uuid4().hex
                        record['name'] = available_name(
                            record['name'], self.records + self.held_records
                        )
                        record = seal(record)
                        item = record
                        self.notices.append(
                            'Gleichnamiger Vergleich als eigene Kopie erhalten'
                        )
                    ids.add(record['id'])
                    names.add(record['name'])
                    if unknown_state_ids(record['state'], self.catalog):
                        self.held_records.append(
                            deepcopy(item)
                            if item['checksum'].lower() == checksum(item)
                            else record
                        )
                        continue
                    self.records.append(record)
                    if not is_current_stamp(self.catalog, record['data_stamp']):
                        self.notices.append(
                            record['name'] + ': anderer Datenstand – vorläufig'
                        )
                    if ignored:
                        self.notices.append(
                            'Zusatzfelder ignoriert: ' + ', '.join(ignored)
                        )
                except FutureFormat as error:
                    self.read_only.add(self.path)
                    self.notices.append(
                        'Neuere Datensatzversion: Speicherdatei unverändert; '
                        + str(error)
                    )
                except StorageError as error:
                    self.notices.append('Vergleich nicht geladen: ' + str(error))
            if doc.get('current') is not None:
                try:
                    checked, _ = validate_record(
                        doc['current'], self.catalog, _own_unknown_ids=True
                    )
                    if unknown_state_ids(checked['state'], self.catalog):
                        original = doc['current']
                        self.held_current = (
                            deepcopy(original)
                            if original['checksum'].lower() == checksum(original)
                            else checked
                        )
                    else:
                        self.current = checked
                except FutureFormat as error:
                    self.read_only.add(self.path)
                    self.notices.append(
                        'Neuere Version des letzten Stands; Speicherdatei unverändert: '
                        + str(error)
                    )
                except StorageError as error:
                    self.notices.append('Letzter Stand nicht geladen: ' + str(error))

        def settings(payload):
            data = decode(payload)
            if type(data.get('keep_screen_on')) is not bool:
                raise StorageError('Einstellungen ungültig')
            return data

        prefs = self._read_recover(self.settings_path, settings)
        if prefs:
            self.keep_screen_on = prefs['keep_screen_on']
            language = prefs.get('game_names_language', 'de')
            if language in (
                'de',
                'en',
                'fr',
                'es',
                'ru',
                'ja',
                'ko',
                'zh-Hans',
                'zh-Hant',
            ):
                self.game_names_language = language
        return self

    def commit(
        self, *, records=None, current=None, replace_current=False, control=None
    ):
        previous_records, previous_current = self.records, self.current
        if records is not None:
            self.records = records
        if replace_current:
            self.current = current
        try:
            self.save(control=control)
        except Exception:
            self.records, self.current = previous_records, previous_current
            raise

    def save(self, *, control=None):
        if self.path in self.read_only:
            raise FutureFormat(
                'Vergleiche nicht überschrieben: neuere oder ungesicherte Datei'
            )
        if len(self.records) + len(self.held_records) > MAX_RECORDS:
            raise StorageError(
                'Maximal 1000 Vergleiche einschließlich erhaltener neuerer Einträge'
            )
        if control:
            control.phase(1, 1, 'Bereite Speicherung vor')
        payload = canonical(
            envelope(
                self.records + self.held_records,
                data_stamp(self.catalog),
                self.app_version,
                current=self.current if self.current is not None else self.held_current,
            )
        )
        if len(payload) > MAX_BYTES:
            raise StorageError('Speicherdatei größer als 5 MB')
        if control:
            control.before_commit()
        atomic_write(self.path, payload)

    def save_settings(self, enabled, *, game_names_language=None):
        if self.settings_path in self.read_only:
            raise FutureFormat('Einstellungsdatei bleibt unverändert')
        doc = envelope([], data_stamp(self.catalog), self.app_version)
        doc['keep_screen_on'] = bool(enabled)
        language = (
            self.game_names_language
            if game_names_language is None
            else game_names_language
        )
        if language not in (
            'de',
            'en',
            'fr',
            'es',
            'ru',
            'ja',
            'ko',
            'zh-Hans',
            'zh-Hant',
        ):
            raise StorageError('Unbekannte Spielnamensprache')
        doc['game_names_language'] = language
        atomic_write(self.settings_path, canonical(doc))
        self.keep_screen_on = bool(enabled)
        self.game_names_language = language

    def save_current(self, vm, *, edited=False):
        previous = self.current
        record = make_record(
            vm, 'Automatisch', data_stamp(self.catalog), identifier='autosave'
        )
        if previous:
            if 'inventory_refs' in previous:
                record['inventory_refs'] = deepcopy(previous['inventory_refs'])
            record['data_stamp'] = deepcopy(previous['data_stamp'])
            if not edited:
                record['modified'] = previous['modified']
        if previous and record['state'] == previous['state'] and not edited:
            record = previous
        if self.held_current is not None:
            # Keep the original autosave as an inactive ordinary record before
            # replacing the current slot. No new transport field/version.
            original_held = self.held_current
            preserved = deepcopy(original_held)
            existing = next(
                (
                    r
                    for r in self.records + self.held_records
                    if r['id'] == preserved['id']
                ),
                None,
            )
            if existing is not None and existing != preserved:
                preserved['id'] = uuid.uuid4().hex
                preserved['name'] = available_name(
                    'Älterer automatischer Stand', self.records + self.held_records
                )
                preserved = seal(preserved)
                existing = None
            elif existing is None and any(
                r['name'] == preserved['name'] for r in self.records + self.held_records
            ):
                preserved['name'] = available_name(
                    preserved['name'], self.records + self.held_records
                )
                preserved = seal(preserved)
            added = existing is None
            if added:
                self.held_records.append(preserved)
            self.held_current = None
            try:
                self.commit(current=seal(record), replace_current=True)
            except Exception:
                if added:
                    self.held_records.remove(preserved)
                self.held_current = original_held
                raise
        else:
            self.commit(current=seal(record), replace_current=True)

    def save_named(self, vm, name, *, overwrite=False, edited=False):
        name = clean_name(name)
        if any(r['name'] == name for r in self.held_records):
            name = available_name(name, self.records + self.held_records)
            self.notices.append('Name bereits vorhanden – als eigene Kopie gespeichert')
        existing = next((r for r in self.records if r['name'] == name), None)
        if existing and not overwrite:
            raise StorageError('Name vorhanden – Überschreiben bestätigen')
        if not existing and len(self.records) + len(self.held_records) >= MAX_RECORDS:
            raise StorageError('Maximal 1000 Vergleiche')
        record = make_record(
            vm,
            name,
            data_stamp(self.catalog),
            identifier=existing['id'] if existing else None,
        )
        # A confirmed name replacement saves the active draft, including its
        # explicitly adopted origin and inventory references. The destination
        # contributes its ID/name, not stale provenance. With no active draft,
        # retain the existing origin for the established programmatic API.
        origin = self.current or existing
        if origin:
            if 'inventory_refs' in origin:
                record['inventory_refs'] = deepcopy(origin['inventory_refs'])
            record['data_stamp'] = deepcopy(origin['data_stamp'])
            if not edited:
                record['modified'] = origin['modified']
        record = seal(record)
        self.commit(
            records=[r for r in self.records if r['id'] != record['id']] + [record]
        )
        return record

    def adopt_current_data_stamp(self, *, confirmed=False):
        """Explicit adoption only; ordinary editing never changes provenance."""
        if not confirmed:
            raise StorageError('Übernahme auf aktuellen Datenstand bestätigen')
        if self.current is None:
            return
        current = deepcopy(self.current)
        current['data_stamp'] = data_stamp(self.catalog)
        current['updated_utc'] = utc_now()
        self.commit(current=seal(current), replace_current=True)

    def rename(self, identifier, name):
        name = clean_name(name)
        if any(r['name'] == name and r['id'] != identifier for r in self.held_records):
            name = available_name(name, self.records + self.held_records)
            self.notices.append('Name bereits vorhanden – als eigene Kopie umbenannt')
        if any(r['name'] == name and r['id'] != identifier for r in self.records):
            raise StorageError('Name vorhanden')
        records = deepcopy(self.records)
        record = next(r for r in records if r['id'] == identifier)
        record['name'] = name
        record['checksum'] = checksum(record)
        self.commit(records=records)

    def delete(self, identifier):
        self.commit(records=[r for r in self.records if r['id'] != identifier])

    def export(self, identifier=None):
        records = [
            r for r in self.records if identifier is None or r['id'] == identifier
        ]
        return canonical(envelope(records, data_stamp(self.catalog), self.app_version))

    def import_file(self, payload, *, control=None):
        result = import_records(
            payload, self.catalog, self.records + self.held_records, control=control
        )
        if (
            len(self.records) + len(self.held_records) + len(result['records'])
            > MAX_RECORDS
        ):
            raise StorageError('Maximal 1000 Vergleiche')
        if result['records']:
            self.commit(records=self.records + result['records'], control=control)
        elif control:
            control.check()
        return result
