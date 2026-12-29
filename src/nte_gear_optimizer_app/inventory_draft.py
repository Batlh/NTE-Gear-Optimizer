"""Kivy-free inventory form state. Missing facts remain explicitly unknown."""

from copy import deepcopy
from decimal import Decimal, InvalidOperation
import re
import uuid

from .comparison_storage import data_stamp, utc_now
from .inventory_canonical import seal, integer_token, display_integer, display_number
from .stat_aliases import canonical_stat
from .inventory_codec import evidence, fact_value, validate_record, InventoryError


SOURCE_ID = 'LOCAL_USER'
SOURCE = {
    'kind': 'USER_INPUT',
    'reference': None,
    'sha256': None,
    'locator': None,
    'source_patch': None,
    'observed_at_utc': None,
    'status': 'USER_PROVIDED_NOT_GAME_DATA',
}


def fact(value=None, *, state=None, reason=None):
    state = state or ('UNKNOWN' if value is None else 'KNOWN')
    return {
        'state': state,
        'value': value if state == 'KNOWN' else None,
        'source_refs': [SOURCE_ID],
        'reason': None if state == 'KNOWN' else reason or 'Nicht angegeben',
    }


def stat(stat_id=None, *, value=None, slot=None):
    result = {
        'stat_id': fact(stat_id),
        'value': fact(value),
        'unit': fact(evidence()['stat_units'].get(stat_id)),
    }
    if slot is not None:
        result['slot'] = slot
    return result


def new_record(kind, catalog):
    record = {
        'format_version': 1,
        'record_type': kind,
        'id': str(uuid.uuid4()),
        'updated_utc': utc_now(),
        'data_stamp': data_stamp(catalog),
        'modified': False,
        'sources': {SOURCE_ID: deepcopy(SOURCE)},
    }
    if kind in ('MODULE', 'CARTRIDGE'):
        record.update(
            rarity=fact(),
            enhancement_level=fact(),
            substats=[stat(slot=i) for i in range(1, 5)],
        )
    if kind == 'MODULE':
        record.update(
            module_type=fact(),
            native_shape_id=fact(),
            main_stats={k: stat(k) for k in ('STAT_ATK', 'STAT_HP')},
        )
    elif kind == 'CARTRIDGE':
        record.update(set_id=fact(), main_stat=stat())
    elif kind == 'ARK':
        record.update(
            rarity=fact(),
            ark_id=fact(),
            level=fact(),
            ascension_stage=fact(),
            mixing=fact(),
            main_stat=stat(),
            secondary_stat=stat(),
        )
    elif kind == 'ASSIGNMENT':
        record.update(
            relationship='EQUIPPED',
            item_id=None,
            character_id=fact(),
            build_id=fact(state='EMPTY', reason='Tatsächliche Ausrüstung, kein Plan'),
            awakening_stage=fact(),
            awakening_selection=fact(),
        )
    else:
        raise InventoryError('INV-S01', 'Unbekannter Inventartyp')
    return seal(record)


def pointer(record, path):
    node = record
    parts = path.split('.')
    for key in parts[:-1]:
        node = node[int(key)] if isinstance(node, list) else node[key]
    key = int(parts[-1]) if isinstance(node, list) else parts[-1]
    return node, key


class RecordDraft:
    def __init__(self, record, catalog):
        self.record = deepcopy(record)
        self.catalog = catalog
        self.errors = {}
        self.raw_inputs = {}

    def set_unknown(self, path, *, state='UNKNOWN'):
        parent, key = pointer(self.record, path)
        parent[key] = fact(state=state)
        self.errors.pop(path, None)
        self.raw_inputs.pop(path, None)

    def set_value(self, path, value, *, integer=False, numeric=False):
        parent, key = pointer(self.record, path)
        if key == 'stat_id' and canonical_stat(
            parent[key].get('value')
        ) == canonical_stat(value):
            self.errors.pop(path, None)
            return True
        if numeric or integer:
            self.raw_inputs[path] = str(value)
            text = str(value).strip().replace(',', '.')
            if text.endswith('.'):
                text = text[:-1]
            if text.startswith('.'):
                text = '0' + text
            if not re.fullmatch(r'(?:0|[1-9][0-9]*)(?:\.[0-9]+)?', text):
                self.errors[path] = (
                    'Bitte eine nichtnegative Zahl eingeben; unbekannt ist möglich.'
                )
                return False
            if integer and '.' in text:
                self.errors[path] = (
                    'Bitte eine ganze Zahl eingeben oder unbekannt wählen.'
                )
                return False
            if integer and len(text) > 8192:
                self.errors[path] = (
                    'Diese Zahl überschreitet das Dateigrößenbudget; keine Spielwertgrenze.'
                )
                return False
            value = integer_token(text) if integer else text
        parent[key] = fact(value)
        if key == 'stat_id':
            parent['unit'] = fact(evidence()['stat_units'].get(value))
        self.errors.pop(path, None)
        return True

    def validated(self):
        if self.errors:
            raise InventoryError(
                'INV-V01', 'Ungültige Eingabe: ' + ', '.join(self.errors)
            )
        record = deepcopy(self.record)
        record['sources'][SOURCE_ID] = deepcopy(SOURCE)
        # Editing an imported fact explicitly switches only that fact to the
        # local source; all untouched imported provenance is preserved.
        return validate_record(seal(record), catalog=self.catalog)


def summary(record, catalog=None):
    from .game_names import display_name
    from .inventory_fields import display_choice

    kind = record['record_type']
    if kind == 'MODULE':
        from .console_presentation import ConsolePresentation

        return ConsolePresentation().title(record).rstrip(' ·')
    rarity = fact_value(record.get('rarity')) or 'unbekannt'
    level = fact_value(record.get('level', record.get('enhancement_level')))
    level_text = display_integer(level) if level is not None else 'unbekannt'
    if kind == 'ARK':
        identifier = fact_value(record.get('ark_id'))
        candidates = (
            (catalog or {}).get('Arks', [])
            + evidence()['current_arks']
            + evidence()['legacy_arks']
        )
        row = next((r for r in candidates if r['ArkID'] == identifier), {})
        name = display_name(
            'ARK', identifier, row.get('ArkName') or 'Ark unbekannt', catalog=catalog
        )
    elif kind == 'CARTRIDGE':
        identifier = fact_value(record.get('set_id'))
        row = next(
            (
                r
                for r in evidence()['current_sets'] + evidence()['legacy_sets']
                if r['SetID'] == identifier
            ),
            {},
        )
        name = display_name(
            'SET', identifier, row.get('SetName') or 'Set unbekannt', catalog=catalog
        )
    else:
        return 'Zuordnung'
    main = record.get('main_stat', {})
    stat = fact_value(main.get('stat_id'))
    label = (
        display_choice('stat_id', stat, catalog or {})
        if stat
        else 'Hauptwert unbekannt'
    )
    value = fact_value(main.get('value'))
    value_text = display_number(value) if value is not None else 'unbekannt'
    if fact_value(main.get('unit')) == 'PERCENT_POINTS':
        value_text += ' %'
    return f'{name} · {rarity} · Stufe {level_text} · {label} {value_text}'
