"""Inventory transport validation. Local issues never reject unrelated items.

No scoring, stat interpolation, gameplay aliases or network access belong here.
"""

from collections import Counter, defaultdict
from copy import deepcopy
from functools import lru_cache
from importlib.resources import files
import json
import re

from .comparison_storage import (
    StorageError,
    _unique_pairs,
    _no_float,
    has_noncanonical_number,
    ensure_utf8_strings,
)
from .inventory_schema import load_contract, validate, SchemaError
from .inventory_canonical import canonical, checksum, seal, integer_token

MAX_BYTES = 16 * 1024 * 1024
MAX_DEPTH = 20
MAX_RECORDS = 2000
MAX_RECORD_BYTES = 8192
MAX_HEADER_BYTES = 4096
CONTENT_TYPE = 'NTE_INVENTORY'
FORMAT_VERSION = 1


class InventoryError(StorageError):
    def __init__(self, code, message):
        super().__init__(code + ': ' + message)
        self.code = code


@lru_cache(maxsize=1)
def contract():
    return load_contract()


@lru_cache(maxsize=1)
def evidence():
    return json.loads(
        files('nte_gear_optimizer_app')
        .joinpath('assets/inventory/catalogue_evidence.json')
        .read_text(encoding='utf-8')
    )


def decode(payload):
    if len(payload) > MAX_BYTES:
        raise InventoryError('INV-E03', 'Datei größer als 16 MiB')
    try:
        value = json.loads(
            payload.decode('utf-8'),
            object_pairs_hook=_unique_pairs,
            parse_float=_no_float,
            parse_constant=_no_float,
            parse_int=integer_token,
        )
        ensure_utf8_strings(value)

        def depth(node, level=0):
            if level > MAX_DEPTH:
                raise InventoryError('INV-E03', 'Datei tiefer als 20 Ebenen')
            if isinstance(node, dict):
                for child in node.values():
                    depth(child, level + 1)
            elif isinstance(node, list):
                for child in node:
                    depth(child, level + 1)

        depth(value)
    except InventoryError:
        raise
    except (UnicodeError, RecursionError, json.JSONDecodeError, StorageError) as error:
        raise InventoryError(
            'INV-E01', 'Ungültiges UTF-8/JSON: ' + str(error)
        ) from error
    if not isinstance(value, dict):
        raise InventoryError('INV-E01', 'Dateikopf fehlt')
    if value.get('content_type') != CONTENT_TYPE:
        raise InventoryError(
            'INV-E02', 'Falsche Dateiart: Inventardatei erforderlich, kein Vergleich'
        )
    if type(value.get('format_version')) is not int or value['format_version'] != 1:
        raise InventoryError(
            'INV-E02', 'Unbekannte Inventarversion; Datei unverändert lassen'
        )
    records = value.get('records')
    if not isinstance(records, list) or len(records) > MAX_RECORDS:
        raise InventoryError('INV-E03', 'Höchstens 2000 Datensätze je Datei')
    header = {**value, 'records': []}
    if has_noncanonical_number(header):
        if any(
            hasattr(v, 'token') and re.fullmatch(r'-?[0-9]+', v.token)
            for _, v in walk(header)
        ):
            raise InventoryError('INV-E05', 'Kopfzahl überschreitet das Bytebudget')
        raise InventoryError('INV-E01', 'Kopf enthält keine kanonischen Ganzzahlen')
    if len(canonical(header)) > MAX_HEADER_BYTES:
        raise InventoryError('INV-E05', 'Kopf größer als 4096 Bytes')
    try:
        validate(header, contract(), contract())
    except SchemaError as error:
        raise InventoryError('INV-S01', str(error)) from error
    return value


def fact_value(fact):
    return (
        fact.get('value')
        if isinstance(fact, dict) and fact.get('state') == 'KNOWN'
        else None
    )


def walk(node, path='$'):
    yield path, node
    if isinstance(node, dict):
        for key, child in node.items():
            yield from walk(child, path + '.' + key)
    elif isinstance(node, list):
        for i, child in enumerate(node):
            yield from walk(child, path + '[' + str(i) + ']')


def _record_schema(record):
    name = str(record.get('record_type', '')).lower()
    if name not in ('module', 'cartridge', 'ark', 'assignment'):
        raise InventoryError('INV-S01', 'Unbekannter Inventartyp')
    return contract()['$defs'][name]


def _schema_ref(schema):
    if '$ref' not in schema:
        return schema
    target = contract()
    for key in schema['$ref'][2:].split('/'):
        target = target[key]
    return target


def strip_extras(value, schema, extras, path='$'):
    schema = _schema_ref(schema)
    if isinstance(value, dict):
        props = schema.get('properties')
        if props is None:
            child_schema = schema.get('additionalProperties')
            if isinstance(child_schema, dict):
                return {
                    k: strip_extras(v, child_schema, extras, path + '.' + k)
                    for k, v in value.items()
                }
            return deepcopy(value)
        result = {}
        for key, child in value.items():
            if key not in props:
                extras.append(path + '.' + key)
            else:
                result[key] = strip_extras(child, props[key], extras, path + '.' + key)
        return result
    if isinstance(value, list):
        prefix = schema.get('prefixItems', [])
        return [
            strip_extras(
                child,
                prefix[i] if i < len(prefix) else schema.get('items', {}),
                extras,
                path + '[' + str(i) + ']',
            )
            for i, child in enumerate(value)
        ]
    return deepcopy(value)


def validate_record(raw, *, catalog, _own_unknown_ids=False):
    try:
        return _validate_record(raw, catalog=catalog, _own_unknown_ids=_own_unknown_ids)
    except InventoryError:
        raise
    except (TypeError, KeyError, AttributeError) as error:
        raise InventoryError(
            'INV-S01', 'Datensatzstruktur ungültig: ' + str(error)
        ) from error


def _validate_record(raw, *, catalog, _own_unknown_ids=False):
    """Return normalized record and local diagnostics, after raw checksum first."""
    if not isinstance(raw, dict):
        raise InventoryError('INV-S01', 'Datensatz ist kein Objekt')
    if has_noncanonical_number(raw):
        if any(
            hasattr(v, 'token') and re.fullmatch(r'-?[0-9]+', v.token)
            for _, v in walk(raw)
        ):
            raise InventoryError(
                'INV-E04', 'Datensatzzahl überschreitet das Bytebudget'
            )
        raise InventoryError('INV-V01', 'Dezimalwerte als Text, keine JSON-Floats')
    raw_bytes = canonical(raw)
    if len(raw_bytes) > MAX_RECORD_BYTES:
        raise InventoryError(
            'INV-E04', 'Datensatz größer als 8192 Bytes; Quellen nicht gekürzt'
        )
    modified = raw.get('checksum') != checksum(raw)
    kind = raw.get('record_type')
    warnings = []

    def warn(code, message, path='$'):
        warnings.append({'code': code, 'message': message, 'path': path})

    def reject(code, message):
        raise InventoryError(code, message)

    # Give precise structural diagnostics, then validate the entire bundled schema.
    if kind in ('MODULE', 'CARTRIDGE'):
        subs = raw.get('substats')
        if not isinstance(subs, list) or [
            s.get('slot') if isinstance(s, dict) else None for s in subs
        ] != [1, 2, 3, 4]:
            reject(
                'INV-V03',
                'Genau vier Nebenwertplätze in Reihenfolge 1 bis 4 erforderlich',
            )
    if kind == 'MODULE':
        main = raw.get('main_stats', {})
        if not isinstance(main, dict) or set(main) != {'STAT_ATK', 'STAT_HP'}:
            reject('INV-M01', 'Modul benötigt beide Hauptwerte ANG und LP')
        for key, stat in main.items():
            if (
                not isinstance(stat, dict)
                or fact_value(stat.get('stat_id')) != key
                or fact_value(stat.get('unit')) != 'FLAT'
            ):
                reject(
                    'INV-M01',
                    'Modul-Hauptwerte müssen ANG und LP mit Einheit FLAT sein',
                )
    e = evidence()
    sources = raw.get('sources', {})
    for path, node in walk(raw):
        if not isinstance(node, dict) or 'state' not in node:
            continue
        refs = node.get('source_refs', [])
        if (
            not isinstance(sources, dict)
            or not isinstance(refs, list)
            or not refs
            or any(not isinstance(ref, str) or ref not in sources for ref in refs)
        ):
            reject(
                'INV-S03',
                'Quellenverweis fehlt oder ist nicht lokal auflösbar: ' + path,
            )
        if node.get('state') in ('UNKNOWN', 'EMPTY', 'NOT_APPLICABLE'):
            warn('INV-V04', 'Angabe nicht bekannt: ' + path, path)
        if node.get('state') == 'KNOWN' and path.endswith('.value'):
            val = node.get('value')
            if (
                not isinstance(val, str)
                or re.fullmatch(r'(?:0|[1-9][0-9]*)(?:\.[0-9]+)?', val) is None
            ):
                reject('INV-V01', 'Wert muss nichtnegativer Dezimaltext sein: ' + path)
    if kind == 'CARTRIDGE':
        main_id = fact_value(raw.get('main_stat', {}).get('stat_id'))
        if main_id is not None and main_id not in e['cartridge_main_ids']:
            reject('INV-C01', 'Dieser Hauptwert ist für Kassetten nicht belegt')
    stat_nodes = []
    for path, node in walk(raw):
        if isinstance(node, dict) and {'stat_id', 'value', 'unit'} <= node.keys():
            stat_nodes.append((path, node))
            stat = fact_value(node['stat_id'])
            unit = fact_value(node['unit'])
            if (
                stat in e['stat_units']
                and unit is not None
                and unit != e['stat_units'][stat]
            ):
                reject('INV-V02', 'Einheit passt nicht zur Stat-ID: ' + path)
    if kind in ('MODULE', 'CARTRIDGE'):
        from .stat_aliases import canonical_stat

        stats = [canonical_stat(fact_value(s.get('stat_id'))) for s in raw['substats']]
        if len([v for v in stats if v is not None]) != len(
            set(v for v in stats if v is not None)
        ):
            warn(
                'INV-V05',
                'Doppelte Stat-ID: für verschiedene Plätze nicht als verboten belegt',
            )
        if any(fact_value(s.get('value')) is not None for s in raw['substats']):
            warn(
                'INV-V06',
                'Harter Nebenwertbereich ungeprüft; Eingaben bleiben erhalten',
            )
        enhancement = fact_value(raw.get('enhancement_level'))
        if type(enhancement) is int and enhancement > 20:
            warn('INV-V10', 'Verstärkungsgrenze für diese Seltenheit ungeprüft')
    if kind == 'ARK':
        for name, low, high in [
            ('level', 1, 80),
            ('ascension_stage', 0, 6),
            ('mixing', 1, 5),
        ]:
            val = fact_value(raw.get(name))
            if val is not None and (type(val) is not int or not low <= val <= high):
                reject('INV-A01', 'Ark-Achse außerhalb des Bereichs: ' + name)
            if val is None:
                warn('INV-A03', 'Ark-Achse unbekannt: ' + name, '$.' + name)
        level, stage = (
            fact_value(raw.get('level')),
            fact_value(raw.get('ascension_stage')),
        )
        if level is not None and stage is not None:
            row = next(r for r in e['ark_stage_domain'] if r['stage'] == stage)
            if not row['floor'] <= level <= row['cap']:
                reject(
                    'INV-A02', 'Ark-Stufe liegt außerhalb des belegten Sternbereichs'
                )
    if kind == 'ASSIGNMENT':
        stage, slots = (
            fact_value(raw.get('awakening_stage')),
            fact_value(raw.get('awakening_selection')),
        )
        char, build = (
            fact_value(raw.get('character_id')),
            fact_value(raw.get('build_id')),
        )
        if slots is not None and (
            not isinstance(slots, list)
            or len(slots) != len(set(slots))
            or any(v not in ['A1', 'A2', 'A3', 'A4', 'A5', 'A6'] for v in slots)
            or stage is not None
            and len(slots) != stage
        ):
            reject(
                'INV-R05',
                'Erwachen-Auswahl muss eindeutige Plätze passend zur Stufe enthalten',
            )
        if (stage is not None or slots is not None) and char is None:
            reject('INV-R05', 'Bekanntes Erwachen benötigt Charakterkontext')
        relationship = raw.get('relationship')
        if relationship == 'EQUIPPED' and (
            char is None or raw.get('build_id', {}).get('state') != 'EMPTY'
        ):
            reject('INV-R06', 'Ausgerüstet benötigt Charakter und bewusst leeren Build')
        if relationship == 'PLANNED' and build is None:
            reject('INV-R06', 'Geplant benötigt einen gespeicherten Build')
    # Identity namespaces remain explicit; never guess prefix/name aliases.
    registry = e['registry']
    ids = {r['CanonicalID'] for r in registry}
    ids.update(e['stat_units'])
    chars = {r['CharacterID'] for r in catalog.get('Characters', [])}
    chars.update(r['ResearchCharacterID'] for r in e['character_type_rows']['Rows'])
    sets = {r['SetID'] for r in e['legacy_sets']} | {
        r['SetID'] for r in e['current_sets']
    }
    arks = {r['ArkID'] for r in e['legacy_arks']} | {
        r['ArkID'] for r in e['current_arks']
    }
    for path, node in walk(raw):
        if not isinstance(node, dict):
            continue
        for key, allowed in [
            ('stat_id', ids),
            ('native_shape_id', ids),
            ('set_id', sets),
            ('ark_id', arks),
            ('character_id', chars),
        ]:
            if key in node:
                identity = fact_value(node[key])
                if identity is not None and identity not in allowed:
                    if _own_unknown_ids and key in {'ark_id', 'set_id', 'character_id'}:
                        warn(
                            'INV-R07',
                            'Eintrag benötigt eine neuere App-Version',
                            '$.' + key,
                        )
                    else:
                        reject('INV-R07', 'Unbekannte Master-ID: ' + str(identity))
    schema = _record_schema(raw)
    try:
        validate(raw, schema, contract())
    except SchemaError as error:
        reject('INV-S01', str(error))
    from .inventory_reference import reference_hints

    warnings.extend(reference_hints(raw, catalog))
    extras = []
    record = strip_extras(raw, schema, extras)
    if extras:
        warn(
            'INV-S02', 'Zusatzfelder nach Roh-Prüfsumme ignoriert: ' + ', '.join(extras)
        )
    if modified:
        record['modified'] = True
        warn('INV-T01', 'Prüfsumme abweichend: verändert oder nicht vom Tool erzeugt')
    if raw.get('modified'):
        warn(
            'INV-T02',
            'Bereits als verändert markiert; erst eigene Bearbeitung und Speichern bestätigt neuen Stand',
        )
    stamp = record['data_stamp']
    if stamp != {
        'package_id': 'NTE_PATCH_' + catalog['Patch'],
        'package_sha256': catalog['PayloadSHA256'],
    }:
        # Review decision 4C4F606E...F70D6BD: stamp is input provenance,
        # not an engine ruleset selector. No INV-T04 gate in 2C-2.
        warn('INV-T03', 'anderer Datenstand – Ergebnis vorläufig')
    # strip_extras has already produced an independently owned record.
    record['checksum'] = checksum(record)
    return record, warnings


def normalized_record_warnings(record, warnings, *, encoded):
    """Diagnostics for the already checked normalized bytes, no second check.

    Raw-checksum/stripped-extra notices apply to the incoming version only.
    The private committed version is sealed and retains its modified marker.
    Field warnings keep canonical transport traversal order, as before.
    """
    import copy

    field_warnings = [
        copy.deepcopy(w)
        for w in warnings
        if w['code'] not in ('INV-S02', 'INV-T01', 'INV-T02', 'INV-T03')
    ]
    if any(w['path'] != '$' for w in field_warnings):
        order = {path: n for n, (path, _) in enumerate(walk(json.loads(encoded)))}
        field_warnings = [w for w in field_warnings if w['path'] in order]
        unknown = [w for w in field_warnings if w['code'] == 'INV-V04']
        unknown.sort(key=lambda warning: order[warning['path']])
        field_warnings = unknown + [w for w in field_warnings if w['code'] != 'INV-V04']
    if record.get('modified'):
        field_warnings.append(
            {
                'code': 'INV-T02',
                'message': 'Bereits als verändert markiert; erst eigene Bearbeitung und Speichern bestätigt neuen Stand',
                'path': '$',
            }
        )
    field_warnings.extend(copy.deepcopy(w) for w in warnings if w['code'] == 'INV-T03')
    return field_warnings


def semantic_content(record):
    return {k: v for k, v in record.items() if k not in ('checksum', 'updated_utc')}


def validate_file(
    payload,
    *,
    catalog,
    existing=(),
    build_ids=(),
    archived=(),
    control=None,
    _record_validator=None,
):
    if control:
        control.check()
    doc = decode(payload)
    records, rejected, diagnostics = [], [], {}
    candidates = doc['records']
    counts = Counter(
        r['id']
        for r in candidates
        if isinstance(r, dict) and isinstance(r.get('id'), str)
    )
    ambiguous = {key for key, count in counts.items() if count > 1}
    for i, raw in enumerate(candidates):
        if control:
            control.progress(i, len(candidates))
        try:
            if isinstance(raw, dict) and any(
                isinstance(raw.get(key), str) and raw[key] in ambiguous
                for key in ('id', 'item_id')
            ):
                raise InventoryError(
                    'INV-I01', 'Mehrdeutige ID innerhalb der Eingangsgruppe'
                )
            record, warnings = (_record_validator or validate_record)(
                raw, catalog=catalog
            )
            records.append(record)
            diagnostics[record['id']] = warnings
        except InventoryError as error:
            rejected.append(
                {
                    'index': i,
                    'id': raw.get('id') if isinstance(raw, dict) else None,
                    'code': error.code,
                    'reason': str(error),
                }
            )
    if control:
        control.progress(len(candidates), len(candidates))
    items = {
        r['id']: r for r in [*existing, *records] if r['record_type'] != 'ASSIGNMENT'
    }
    equipped, planned = defaultdict(list), defaultdict(list)
    all_assignments = [
        r
        for r in [*existing, *records]
        if r['record_type'] == 'ASSIGNMENT' and r['id'] not in archived
    ]
    for r in all_assignments:
        if r['relationship'] == 'EQUIPPED':
            equipped[r['item_id']].append(r['id'])
        else:
            planned[(r['item_id'], fact_value(r['build_id']))].append(r['id'])
    valid, deferred = [], []
    for r in records:
        if control:
            control.check()
        if r['record_type'] == 'ASSIGNMENT' and r['id'] not in archived:
            code = None
            if r['item_id'] not in items:
                code = 'INV-R03'
            elif (
                r['relationship'] == 'EQUIPPED' and len(set(equipped[r['item_id']])) > 1
            ):
                code = 'INV-R01'
            elif (
                r['relationship'] == 'PLANNED'
                and len(set(planned[(r['item_id'], fact_value(r['build_id']))])) > 1
            ):
                code = 'INV-R02'
            if code:
                deferred.append(
                    {
                        'record': r,
                        'code': code,
                        'reason': 'Zuordnung zurückgestellt; Stück und andere Datensätze bleiben erhalten',
                    }
                )
                continue
            if (
                r['relationship'] == 'PLANNED'
                and fact_value(r['build_id']) not in build_ids
            ):
                deferred.append(
                    {
                        'record': r,
                        'code': 'INV-R04',
                        'reason': 'Gespeicherter Vergleich fehlt; kein Vergleich neu angelegt',
                    }
                )
                continue
            item = items[r['item_id']]
            if item['record_type'] == 'ARK':
                ark_id = fact_value(item['ark_id'])
                ark = next(
                    (
                        v
                        for v in evidence()['legacy_arks'] + evidence()['current_arks']
                        if v['ArkID'] == ark_id
                    ),
                    None,
                )
                char = fact_value(r['character_id'])
                rows = [
                    v
                    for v in evidence()['character_type_rows']['Rows']
                    if char in (v['CharacterID'], v['ResearchCharacterID'])
                ]
                from .ark_types import canonical_type as alias

                types = {alias(v['ArkType']) for v in rows}
                if ark and len(types) == 1 and alias(ark['ArkType']) not in types:
                    diagnostics[r['id']].append(
                        {
                            'code': 'INV-A05',
                            'message': 'Ark-Typ passt laut Daten nicht – nur Hinweis',
                            'path': '$.character_id',
                        }
                    )
                elif not ark or len(types) != 1:
                    diagnostics[r['id']].append(
                        {
                            'code': 'INV-A06',
                            'message': 'Ark-Typzuordnung unbekannt – ungefiltert',
                            'path': '$.character_id',
                        }
                    )
        valid.append(r)
    return {
        'records': valid,
        'rejected': rejected,
        'deferred': deferred,
        'diagnostics': diagnostics,
    }


def envelope(records, stamp, app_version):
    return {
        'format_version': 1,
        'content_type': CONTENT_TYPE,
        'app_version': app_version,
        'data_stamp': deepcopy(stamp),
        'records': deepcopy(records),
    }


def export_chunks(records, stamp, app_version):
    """Explicit split; never truncate, including assignments in the count."""
    header = envelope([], stamp, app_version)
    if len(canonical(header)) > MAX_HEADER_BYTES:
        raise InventoryError('INV-E05', 'Kopf größer als 4096 Bytes')
    for r in records:
        if len(canonical(r)) > MAX_RECORD_BYTES:
            raise InventoryError(
                'INV-E04', 'Datensatz zu groß; keine Provenienz gekürzt'
            )
    chunks = []
    for start in range(0, max(1, len(records)), MAX_RECORDS):
        payload = canonical(
            envelope(records[start : start + MAX_RECORDS], stamp, app_version)
        )
        if len(payload) > MAX_BYTES:
            raise InventoryError('INV-E03', 'Export über 16 MiB; nicht gekürzt')
        chunks.append(payload)
    return chunks
