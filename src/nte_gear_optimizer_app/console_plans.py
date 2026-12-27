"""Private console planning. Geometry is decided by the unchanged core layout()."""

from copy import deepcopy
from decimal import Decimal, localcontext
from functools import lru_cache
from importlib.resources import files
import hashlib
import json
from pathlib import Path
import uuid

from nte_gear_optimizer.validation.scoped import layout
from .comparison_storage import atomic_write
from .inventory_adapter import components
from .inventory_codec import fact_value
from .inventory_canonical import canonical


@lru_cache(maxsize=1)
def geometry():
    return json.loads(
        files('nte_gear_optimizer_app')
        .joinpath('assets/console/console_geometry.json')
        .read_text(encoding='utf-8')
    )


def character_geometry(identifier):
    if not identifier:
        return None
    return next(
        (
            r
            for r in geometry()['characters']
            if identifier in (r['character_id'], r['research_id'])
        ),
        None,
    )


def character_aliases(identifier):
    result = {identifier} if identifier else set()
    node = character_geometry(identifier)
    if node:
        result.update(v for v in (node['character_id'], node['research_id']) if v)
    return result


def assignment_notice(plan, records, archived, identifier):
    aliases = character_aliases(plan['character_id'])
    unknown = False
    for row in records:
        if (
            row['record_type'] != 'ASSIGNMENT'
            or row['id'] in archived
            or row.get('item_id') != identifier
            or row['relationship'] != 'EQUIPPED'
        ):
            continue
        character = fact_value(row['character_id'])
        if not aliases or character is None:
            unknown = True
        elif character not in aliases:
            return 'Bei anderem Charakter ausgerüstet – Setzen bleibt möglich'
    return 'Zuordnung im Inventar unbekannt – Setzen bleibt möglich' if unknown else ''


def all_cells():
    return {(r, c) for r in range(1, 6) for c in range(1, 6)}


def usable(mask):
    node = geometry()['masks'].get(mask)
    return None if node is None else all_cells() - {tuple(v) for v in node['blocked']}


def occupied(shape, row, column):
    node = geometry()['shapes'].get(shape)
    return (
        []
        if node is None
        else [(row + r - 1, column + c - 1) for r, c in node['cells']]
    )


def new_plan(character=None, name='Neuer Plan'):
    evidence = character_geometry(character)
    return {
        'id': str(uuid.uuid4()),
        'name': name,
        'character_id': character,
        'mask_id': evidence['mask_id'] if evidence else None,
        'placements': [],
    }


def placement(plan, identifier):
    return next((p for p in plan['placements'] if p['item_id'] == identifier), None)


def candidate_issue(plan, identifier, shape, row, column):
    """Candidate mask and all-item overlap checked separately by the same core.

    Existing placements invalidated by an explicit mask switch remain visible;
    they must not prevent correcting another independent placement.
    """
    if shape not in geometry()['shapes']:
        return 'Form unbekannt – Form ergänzen'
    old = [p for p in plan['placements'] if p['item_id'] != identifier]
    assigned = [p['item_id'] for p in old] + [identifier]
    current = {'cells': occupied(shape, row, column)}
    issue = layout(assigned, [current], usable(plan['mask_id']))
    if issue is None:
        issue = layout(
            assigned,
            [current]
            + [{'cells': occupied(p['shape_id'], p['row'], p['column'])} for p in old],
            all_cells(),
        )
    return (
        None
        if issue is None
        else {
            'ERR_LAYOUT_MODULE_COUNT_INVALID': 'Höchstens 10 Module',
            'ERR_LAYOUT_MASK_REQUIRED': 'Konsolentyp wählen',
            'ERR_LAYOUT_OUT_OF_BOUNDS': 'außerhalb',
            'ERR_LAYOUT_BLOCKED_CELL': 'Feld gesperrt',
            'ERR_LAYOUT_OVERLAP': 'Feld belegt',
        }.get(issue.code, 'Platzierung prüfen')
    )


def possible_places(plan, identifier, shape):
    return [
        (r, c)
        for r in range(1, 6)
        for c in range(1, 6)
        if candidate_issue(plan, identifier, shape, r, c) is None
    ]


def tap_places(plan, identifier, shape):
    """Map occupied touch cells to legal anchors, in contractual reading order.

    Only possible_places/layout decides validity. Prefer the anchor whose first
    occupied cell is tapped, otherwise the first legal anchor covering the cell.
    """
    choices = {}
    for anchor in possible_places(plan, identifier, shape):
        cells = sorted(occupied(shape, *anchor))
        for cell in cells:
            choices.setdefault(cell, anchor)
    for anchor in possible_places(plan, identifier, shape):
        first = min(occupied(shape, *anchor))
        choices[first] = anchor
    return choices


def tap_rejection_reason(plan, identifier, shape, cell):
    """Explain an already rejected tap; never authorize a placement."""
    if shape not in geometry()['shapes']:
        return 'Form unbekannt – Form ergänzen'
    allowed = usable(plan['mask_id'])
    if allowed is None:
        return 'Konsolentyp wählen'
    if cell not in all_cells():
        return 'außerhalb'
    if cell not in allowed:
        return 'Feld gesperrt'
    if any(
        cell in occupied(p['shape_id'], p['row'], p['column'])
        for p in plan['placements']
        if p['item_id'] != identifier
    ):
        return 'Feld belegt'
    if placement(plan, identifier) is None and len(plan['placements']) >= 10:
        return 'Höchstens 10 Module'
    return 'An diesem Feld passt die gewählte Form nicht'


def set_piece(plan, record, row, column):
    shape = fact_value(record.get('native_shape_id'))
    issue = candidate_issue(plan, record['id'], shape, row, column)
    if issue:
        return issue
    previous = placement(plan, record['id'])
    node = {
        'item_id': record['id'],
        'shape_id': shape,
        'row': row,
        'column': column,
        'item_checksum': record['checksum'],
    }
    if previous is None:
        plan['placements'].append(node)
    else:
        previous.update(node)
    return None


def remove_piece(plan, identifier):
    plan['placements'][:] = [
        p for p in plan['placements'] if p['item_id'] != identifier
    ]


def plan_summary(plan, records, archived=()):
    by_id = {r['id']: r for r in records}
    numbers = {}
    missing = {}
    unidentified = 0
    notes = []
    types = {'II': 0, 'III': 0, 'IV': 0}
    cells = set()
    for p in plan['placements']:
        shape = geometry()['shapes'][p['shape_id']]
        types[shape['module_type']] += 1
        cells.update(occupied(p['shape_id'], p['row'], p['column']))
        record = by_id.get(p['item_id'])
        if record is None or p['item_id'] in archived:
            notes.append({'item_id': p['item_id'], 'status': 'Stück entfernt'})
            continue
        if fact_value(record.get('native_shape_id')) != p['shape_id']:
            notes.append(
                {
                    'item_id': p['item_id'],
                    'status': 'Form geändert – gespeicherte Platzierung prüfen',
                }
            )
        elif record['checksum'] != p['item_checksum']:
            notes.append(
                {
                    'item_id': p['item_id'],
                    'status': 'Werte geändert – aktuelle Werte zählen',
                }
            )
        for path, node, active in components(record):
            if active is False:
                continue
            from .stat_aliases import canonical_stat

            stat = canonical_stat(fact_value(node.get('stat_id')))
            unit = fact_value(node.get('unit'))
            value = fact_value(node.get('value'))
            if stat is None or unit is None:
                unidentified += 1
                continue
            key = (stat, unit)
            if active is None or value is None:
                missing[key] = missing.get(key, 0) + 1
                continue
            number = Decimal(value)
            if not number.is_finite():
                missing[key] = missing.get(key, 0) + 1
                continue
            numbers.setdefault(key, []).append(number)
    totals = []
    for key in sorted(numbers.keys() | missing.keys()):
        values = numbers.get(key, [])
        with localcontext() as context:
            context.prec = max(
                120,
                sum(
                    len(v.as_tuple().digits) + abs(v.as_tuple().exponent)
                    for v in values
                )
                + len(values)
                + 1,
            )
            total = format(sum(values, Decimal(0)), 'f')
        totals.append(
            {
                'stat_id': key[0],
                'unit': key[1],
                'value': total,
                'missing': missing.get(key, 0) + unidentified,
                'at_least': bool(missing.get(key, 0) or unidentified),
            }
        )
    issue = layout(
        [p['item_id'] for p in plan['placements']],
        [
            {'cells': occupied(p['shape_id'], p['row'], p['column'])}
            for p in plan['placements']
        ],
        usable(plan['mask_id']),
    )
    return {
        'totals': totals,
        'unknown_components': unidentified,
        'notes': notes,
        'occupied': len(cells),
        'types': types,
        'layout_issue': None if issue is None else issue.code,
    }


def module_rows(plan, records, archived=(), shape_filter=None, type_filter=None):
    equipped = set()
    aliases = {plan['character_id']}
    ch = character_geometry(plan['character_id'])
    if ch:
        aliases.update(v for v in [ch['character_id'], ch['research_id']] if v)
    for row in records:
        if (
            row['id'] not in archived
            and row['record_type'] == 'ASSIGNMENT'
            and row['relationship'] == 'EQUIPPED'
            and fact_value(row['character_id']) in aliases - {None}
        ):
            equipped.add(row['item_id'])
    rows = []
    availability = {}
    for row in records:
        if row['id'] in archived or row['record_type'] != 'MODULE':
            continue
        shape = fact_value(row['native_shape_id'])
        kind = fact_value(row['module_type'])
        if shape_filter and shape != shape_filter:
            continue
        if type_filter and kind != type_filter:
            continue
        if shape not in availability:
            availability[shape] = bool(possible_places(plan, '@availability', shape))
        rows.append(
            {
                'record': row,
                'shape_id': shape,
                'equipped_here': row['id'] in equipped,
                'fits': bool(possible_places(plan, row['id'], shape))
                if placement(plan, row['id']) is not None
                else availability[shape],
            }
        )
    return sorted(
        rows,
        key=lambda r: (
            r['shape_id'] not in geometry()['shapes'],
            not r['equipped_here'],
            r['record']['id'],
        ),
    )


def validate_plan(plan):
    if not isinstance(plan, dict) or set(plan) != {
        'id',
        'name',
        'character_id',
        'mask_id',
        'placements',
    }:
        raise ValueError('Planfelder ungültig')
    if (
        not isinstance(plan['id'], str)
        or not plan['id']
        or not isinstance(plan['name'], str)
        or not plan['name'].strip()
    ):
        raise ValueError('Planname fehlt')
    if plan['character_id'] is not None and not isinstance(plan['character_id'], str):
        raise ValueError('Charakter ungültig')
    if plan['mask_id'] is not None and plan['mask_id'] not in geometry()['masks']:
        raise ValueError('Konsolentyp unbekannt')
    if not isinstance(plan['placements'], list) or len(plan['placements']) > 10:
        raise ValueError('Platzierungen ungültig')
    ids = []
    for p in plan['placements']:
        if not isinstance(p, dict) or set(p) != {
            'item_id',
            'shape_id',
            'row',
            'column',
            'item_checksum',
        }:
            raise ValueError('Platzierungsfelder ungültig')
        if (
            not isinstance(p['item_id'], str)
            or not p['item_id']
            or p['shape_id'] not in geometry()['shapes']
        ):
            raise ValueError('Modulbezug ungültig')
        if not isinstance(p['item_checksum'], str) or any(
            type(p[k]) is not int or not 1 <= p[k] <= 5 for k in ['row', 'column']
        ):
            raise ValueError('Koordinaten ungültig')
        ids.append(p['item_id'])
    if len(ids) != len(set(ids)):
        raise ValueError('Modul doppelt')
    return plan


class ConsolePlanStore:
    """Own versioned file; atomic write/.bak, never changes inventory or comparisons."""

    def __init__(self, directory):
        self.path = Path(directory) / 'console_plans.json'
        self.plans = []
        self.current_id = None
        self.notices = []
        self.read_only = False
        self.recovered_from_backup = False

    def _decode(self, payload):
        def pairs(items):
            result = {}
            for k, v in items:
                if k in result:
                    raise ValueError('Doppeltes Feld')
                result[k] = v
            return result

        doc = json.loads(payload.decode('utf-8'), object_pairs_hook=pairs)
        if not isinstance(doc, dict):
            raise ValueError('Plan-Datei ungültig')
        version = doc.get('format_version')
        if type(version) is int and version > 1:
            self.read_only = True
            raise ValueError('Andere Plan-Dateiversion; nicht überschreiben')
        if type(version) is not int or version != 1:
            raise ValueError('Plan-Dateiversion fehlt oder ist beschädigt')
        checksum = doc.get('checksum')
        body = {k: v for k, v in doc.items() if k != 'checksum'}
        if hashlib.sha256(canonical(body)).hexdigest() != checksum:
            raise ValueError('Plan-Prüfsumme abweichend')
        if (
            set(body) != {'content_type', 'format_version', 'current_id', 'plans'}
            or body['content_type'] != 'NTE_CONSOLE_PLANS'
            or not isinstance(body['plans'], list)
        ):
            raise ValueError('Plan-Datei ungültig')
        plans = [deepcopy(validate_plan(p)) for p in body['plans']]
        ids = [p['id'] for p in plans]
        if len(set(ids)) != len(ids) or (
            body['current_id'] is not None and body['current_id'] not in ids
        ):
            raise ValueError('Plan-Auswahl ungültig')
        return plans, body['current_id']

    def load(self):
        if not self.path.exists() and not self.path.with_suffix('.json.bak').exists():
            return self
        try:
            self.plans, self.current_id = self._decode(self.path.read_bytes())
        except Exception as error:
            self.notices.append(
                'Plan stammt aus einer neueren App-Version; Änderungen sind hier nicht möglich'
                if self.read_only
                else 'Plan-Datei fehlt oder ist beschädigt; Sicherung wird geprüft'
            )
            if self.read_only:
                return self
            backup = self.path.with_suffix('.json.bak')
            try:
                self.plans, self.current_id = self._decode(backup.read_bytes())
                self.recovered_from_backup = True
                self.notices.append('Sicherung des Planstands geladen')
            except Exception:
                self.read_only = True
                self.notices.append(
                    'Plan-Datei nicht lesbar; übrige App bleibt nutzbar'
                )
        return self

    def save(self):
        if self.read_only:
            raise ValueError('Plan-Datei geschützt; übrige App bleibt nutzbar')
        body = {
            'content_type': 'NTE_CONSOLE_PLANS',
            'format_version': 1,
            'current_id': self.current_id,
            'plans': deepcopy(self.plans),
        }
        payload = body | {'checksum': hashlib.sha256(canonical(body)).hexdigest()}
        if self.recovered_from_backup and self.path.exists():
            archive = self.path.with_name(
                self.path.stem + '.corrupt_' + uuid.uuid4().hex + self.path.suffix
            )
            self.path.rename(archive)
        atomic_write(self.path, canonical(payload))
        self.recovered_from_backup = False

    def put(self, plan):
        plan = deepcopy(validate_plan(plan))
        before = deepcopy(self.plans), self.current_id
        old = next((i for i, p in enumerate(self.plans) if p['id'] == plan['id']), None)
        if old is None:
            self.plans.append(plan)
        else:
            self.plans[old] = plan
        self.current_id = plan['id']
        try:
            self.save()
        except Exception:
            self.plans, self.current_id = before
            raise

    def delete(self, identifier, *, confirmed=False):
        if not confirmed:
            raise ValueError('Löschen bestätigen')
        before = deepcopy(self.plans), self.current_id
        self.plans = [p for p in self.plans if p['id'] != identifier]
        if self.current_id == identifier:
            self.current_id = self.plans[0]['id'] if self.plans else None
        try:
            self.save()
        except Exception:
            self.plans, self.current_id = before
            raise

    def references(self, identifier):
        return [p['name'] for p in self.plans if placement(p, identifier)]
