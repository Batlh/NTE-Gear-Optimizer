"""Approved 2D-3 interpretation, no serialized identifier migration."""

from copy import deepcopy
import json
from pathlib import Path
import pytest
from nte_gear_optimizer_app.stat_aliases import canonical_stat, unique_stat_choices
from nte_gear_optimizer_app.inventory_adapter import adapt_piece
from nte_gear_optimizer_app.inventory_draft import RecordDraft, stat, fact
from nte_gear_optimizer_app.inventory_fields import fields, display_choice
from nte_gear_optimizer_app.numeric_domains import NUMERIC_FIELDS

F = Path(__file__).parent / 'fixtures/inventory_2c2/inventory_examples'


@pytest.mark.parametrize(
    'kind,name',
    [
        ('MODULE', '01_module.json'),
        ('CARTRIDGE', '02_cartridge.json'),
        ('ARK', '03_ark.json'),
    ],
)
@pytest.mark.parametrize('identifier', ['STAT_CYCLE', 'STAT_CYCLE_INTENSITY'])
@pytest.mark.parametrize('slot', ['x', 'y'])
def test_cycle_consumed_unchanged_record(kind, name, identifier, slot):
    record = json.loads((F / name).read_bytes())['records'][0]
    node = stat(identifier, value='18', slot=1)
    node['unit'] = fact('FLAT')
    record['enhancement_level'] = fact(20)
    record['substats'] = [node]
    if kind == 'CARTRIDGE':
        record['main_stat'] = stat(identifier, value='20')
        record['main_stat']['unit'] = fact('FLAT')
    before = deepcopy(record)
    result = adapt_piece(
        record, {'ScalingStat': 'ANG'}, input_fields=NUMERIC_FIELDS, slot=slot
    )
    assert result['inputs']['CycleIntensity'] == ('38' if kind == 'CARTRIDGE' else '18')
    assert record == before


@pytest.mark.parametrize(
    'identifier',
    ['STAT_CYCLE', 'STAT_CYCLE_INTENSITY', 'STAT_BREAK', 'STAT_BREAK_INTENSITY'],
)
def test_equivalent_selection_preserves_original_fact(identifier):
    record = json.loads((F / '01_module.json').read_bytes())['records'][0]
    record['substats'][0]['stat_id'] = fact(identifier)
    draft = RecordDraft(record, {})
    before = deepcopy(draft.record)
    assert draft.set_value('substats.0.stat_id', canonical_stat(identifier))
    assert draft.record == before


def test_one_choice_per_meaning_and_legal_cartridge_id():
    choices = unique_stat_choices(
        ['STAT_CYCLE', 'STAT_CYCLE_INTENSITY', 'STAT_BREAK', 'STAT_BREAK_INTENSITY']
    )
    assert choices == ['STAT_BREAK_INTENSITY', 'STAT_CYCLE_INTENSITY']
    assert unique_stat_choices(['STAT_CYCLE', 'STAT_BREAK']) == [
        'STAT_BREAK',
        'STAT_CYCLE',
    ]
    for identifier, label in [
        ('STAT_CYCLE', 'Zyklusstärke'),
        ('STAT_CYCLE_INTENSITY', 'Zyklusstärke'),
        ('STAT_BREAK', 'Bruchstärke'),
        ('STAT_BREAK_INTENSITY', 'Bruchstärke'),
    ]:
        assert display_choice('stat_id', identifier, {}) == label
    cartridge = json.loads((F / '02_cartridge.json').read_bytes())['records'][0]
    specs = fields(cartridge, {})
    main = next(s for s in specs if s['path'] == 'main_stat.stat_id')
    assert (
        'STAT_CYCLE' in main['choices']
        and 'STAT_CYCLE_INTENSITY' not in main['choices']
    )


@pytest.mark.parametrize(
    'left,right',
    [('STAT_CYCLE', 'STAT_CYCLE_INTENSITY'), ('STAT_BREAK', 'STAT_BREAK_INTENSITY')],
)
def test_console_same_meaning_single_total(left, right):
    from nte_gear_optimizer_app import console_plans as C
    from nte_gear_optimizer_app.inventory_canonical import seal

    record = json.loads((F / '01_module.json').read_bytes())['records'][0]
    record['native_shape_id'] = fact('SHAPE_VERTICAL_2')
    record['enhancement_level'] = fact(20)
    record['substats'] = [
        stat(left, value='18', slot=1),
        stat(right, value='20', slot=2),
    ]
    for node in record['substats']:
        node['unit'] = fact('FLAT')
    record = seal(record)
    before = deepcopy(record)
    plan = C.new_plan('AKANE')
    assert C.set_piece(plan, record, 2, 1) is None
    summary = C.plan_summary(plan, [record])
    totals = [x for x in summary['totals'] if x['stat_id'] == canonical_stat(left)]
    assert len(totals) == 1 and totals[0]['value'] == '38'
    assert record == before


@pytest.mark.parametrize(
    'identifier',
    ['STAT_CYCLE', 'STAT_CYCLE_INTENSITY', 'STAT_BREAK', 'STAT_BREAK_INTENSITY'],
)
def test_old_identifier_is_selected_in_deduplicated_form(identifier):
    record = json.loads((F / '01_module.json').read_bytes())['records'][0]
    record['substats'][0]['stat_id'] = fact(identifier)
    spec = next(s for s in fields(record, {}) if s['path'] == 'substats.0.stat_id')
    assert identifier in spec['choices']
    assert (
        len(
            [
                v
                for v in spec['choices']
                if canonical_stat(v) == canonical_stat(identifier)
            ]
        )
        == 1
    )


@pytest.mark.parametrize(
    'left,right',
    [('STAT_CYCLE', 'STAT_CYCLE_INTENSITY'), ('STAT_BREAK', 'STAT_BREAK_INTENSITY')],
)
def test_alias_duplicate_warns_without_rejecting(left, right):
    from nte_gear_optimizer_app.inventory_codec import validate_record
    from nte_gear_optimizer_app.inventory_canonical import seal
    from nte_gear_optimizer_app.legacy_reference import load_extended_catalog

    record = json.loads((F / '01_module.json').read_bytes())['records'][0]
    for i, ident in enumerate([left, right]):
        record['substats'][i]['stat_id']['value'] = ident
        record['substats'][i]['unit']['value'] = 'FLAT'
    record = seal(record)
    result, warnings = validate_record(record, catalog=load_extended_catalog())
    assert result == record and any(w['code'] == 'INV-V05' for w in warnings)


def test_break_has_human_hint_and_no_new_input():
    record = json.loads((F / '01_module.json').read_bytes())['records'][0]
    record['substats'][0]['stat_id'] = fact('STAT_BREAK')
    record['substats'][0]['unit'] = fact('FLAT')
    result = adapt_piece(
        record, {'ScalingStat': 'ANG'}, input_fields=NUMERIC_FIELDS, slot='x'
    )
    assert any(
        'Bruchstärke hat hier kein Teil-Eingabefeld' in n for n in result['notes']
    )
    assert not any('STAT_BREAK' in n for n in result['notes'])
