"""Bounded transfer of the existing console-plan format, shared by App/Worker."""

from copy import deepcopy
import hashlib
import json
import uuid
from . import console_plans as C
from .inventory_canonical import canonical

MAX_BYTES = 5 * 1024 * 1024
MAX_PLANS = 1000
MAX_DEPTH = 20


def encode(plans):
    body = {
        'content_type': 'NTE_CONSOLE_PLANS',
        'format_version': 1,
        'current_id': None,
        'plans': deepcopy(plans),
    }
    return canonical(body | {'checksum': hashlib.sha256(canonical(body)).hexdigest()})


def export_plans(store, identifier=None):
    plans = [p for p in store.plans if identifier is None or p['id'] == identifier]
    if identifier is not None and not plans:
        raise ValueError('Plan nicht gefunden')
    chunks = []
    part = []
    size = len(encode([]))
    for plan in plans:
        C.validate_plan(plan)
        n = len(canonical(plan))
        if len(encode([plan])) > MAX_BYTES:
            raise ValueError('Ein einzelner Plan ist größer als 5 MiB')
        if part and (len(part) >= MAX_PLANS or size + n + 1 > MAX_BYTES):
            chunks.append(encode(part))
            part = []
            size = len(encode([]))
        size += n + bool(part)
        part.append(plan)
    if part or not chunks:
        chunks.append(encode(part))
    assert all(len(value) <= MAX_BYTES for value in chunks)
    return chunks


def decode(payload):
    if len(payload) > MAX_BYTES:
        raise ValueError('Datei ist größer als 5 MiB')
    text = payload.decode('utf-8')
    depth = 0
    quoted = False
    escaped = False
    for char in text:
        if quoted:
            if escaped:
                escaped = False
            elif char == '\\':
                escaped = True
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
        elif char in '[{':
            depth += 1
            if depth > MAX_DEPTH:
                raise ValueError('Datei ist zu tief verschachtelt')
        elif char in ']}':
            depth -= 1

    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError('Doppeltes Feld')
            result[key] = value
        return result

    doc = json.loads(
        text,
        object_pairs_hook=pairs,
        parse_constant=lambda x: (_ for _ in ()).throw(ValueError('Ungültige Zahl')),
    )
    if not isinstance(doc, dict):
        raise ValueError('Plan-Datei ungültig')
    kind = doc.get('content_type')
    if kind != 'NTE_CONSOLE_PLANS':
        where = {'NTE_INVENTORY': 'Inventar', 'NTE_COMPARISONS': 'Vergleiche'}.get(kind)
        raise ValueError(
            'Bitte im Bereich ' + where + ' importieren'
            if where
            else 'Keine Konsolenplan-Datei'
        )
    version = doc.get('format_version')
    if type(version) is int and version > 1:
        raise ValueError('Bitte App aktualisieren')
    if (
        type(version) is not int
        or version != 1
        or set(doc)
        != {'content_type', 'format_version', 'current_id', 'plans', 'checksum'}
    ):
        raise ValueError('Plan-Datei ungültig')
    if not isinstance(doc['checksum'], str) or (
        doc['current_id'] is not None and not isinstance(doc['current_id'], str)
    ):
        raise ValueError('Plan-Dateikopf ungültig')
    if not isinstance(doc['plans'], list) or len(doc['plans']) > MAX_PLANS:
        raise ValueError('Höchstens 1.000 Pläne je Import')
    body = {k: v for k, v in doc.items() if k != 'checksum'}
    modified = hashlib.sha256(canonical(body)).hexdigest() != doc['checksum']
    return doc['plans'], modified


def import_plans(store, payload):
    if store.read_only:
        raise ValueError('Plan-Datei geschützt; übrige App bleibt nutzbar')
    incoming, modified = decode(payload)
    staged = deepcopy(store.plans)
    by_id = {p['id']: p for p in staged}
    rows = []
    for raw in incoming:
        try:
            plan = deepcopy(C.validate_plan(raw))
        except (ValueError, TypeError, KeyError) as error:
            rows.append(
                {
                    'name': str(raw.get('name', 'Plan'))
                    if isinstance(raw, dict)
                    else 'Plan',
                    'result': 'REJECTED',
                    'reason': str(error),
                }
            )
            continue
        old = by_id.get(plan['id'])
        if old is not None and canonical(old) == canonical(plan):
            rows.append(
                {'name': plan['name'], 'result': 'SKIPPED', 'reason': 'Gleicher Inhalt'}
            )
            continue
        copied = old is not None
        if copied:
            plan['id'] = str(uuid.uuid4())
            plan['name'] += ' (Kopie)'
        staged.append(plan)
        by_id[plan['id']] = plan
        rows.append(
            {
                'name': plan['name'],
                'result': 'COPIED' if copied else 'ACCEPTED',
                'reason': 'verändert' if modified else 'Übernommen',
            }
        )
    if len(staged) > MAX_PLANS:
        raise ValueError('Import würde mehr als 1.000 Pläne ergeben; nichts übernommen')
    changed = len(staged) != len(store.plans)
    if changed:
        before = store.plans
        store.plans = staged
        try:
            store.save()
        except Exception:
            store.plans = before
            raise
    counts = {
        key: sum(row['result'] == key for row in rows)
        for key in ['ACCEPTED', 'COPIED', 'SKIPPED', 'REJECTED']
    }
    return {
        'rows': rows,
        'counts': counts,
        'modified': modified,
        'changed': changed,
        'summary': f'{counts["ACCEPTED"] + counts["COPIED"]} übernommen · {counts["SKIPPED"]} übersprungen · {counts["REJECTED"]} abgewiesen'
        + (' · verändert' if modified else ''),
    }
