"""Every compiled guide fact remains visible, in the correct profile column."""

from copy import deepcopy
import json
from pathlib import Path
import pytest
from nte_gear_optimizer_app.guide_table_model import table_model, number
from nte_gear_optimizer_app.guide_display import qualifier
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog


def test_all_approved_profiles_values_and_qualifiers():
    c = load_extended_catalog()
    approval = json.loads(
        (Path(__file__).parents[1] / 'data/game_updates/approval.json').read_bytes()
    )
    assert len(c['Profiles']) == approval['erwartet']['profile']
    for profile in c['Profiles']:
        model = table_model(c, profile['CharacterID'], profile['BuildProfileID'])
        facts = [
            r
            for r in c['GuideTargets']
            if r['BuildProfileID'] == profile['BuildProfileID']
        ]
        assert len(model['rows']) == len(facts)
        for fact in facts:
            cell = next(r for r in model['rows'] if r['stat_id'] == fact['StatID'])[
                'cells'
            ][0]
            expected = number(fact.get('Minimum'))
            if fact.get('RangeUpper') is not None:
                expected += ' bis ' + number(fact['RangeUpper'])
            if fact.get('Unit') == 'PERCENT_POINTS':
                expected += ' %'
            assert cell['value'] == expected
            note = qualifier(fact, c)
            assert (note in model['notes']) or (cell['note'] == note)
            assert cell['source_qualifier'] == fact.get('SourceQualifier')


@pytest.mark.parametrize('character', ['ZERO', 'ZANKOU', 'DAFFODILL'])
def test_unselected_profile_columns_are_bound_to_actual_ids(character):
    c = load_extended_catalog()
    model = table_model(c, character)
    assert [p['id'] for p in model['columns']] == [
        p['BuildProfileID'] for p in c['Profiles'] if p['CharacterID'] == character
    ]
    for row in model['rows']:
        assert [x['profile_id'] for x in row['cells']] == [
            p['id'] for p in model['columns']
        ]


def test_selected_zero_only_one_column_and_no_stale_rows():
    c = load_extended_catalog()
    pid = next(p['BuildProfileID'] for p in c['Profiles'] if p['CharacterID'] == 'ZERO')
    assert len(table_model(c, 'ZERO', pid)['columns']) == 1
    assert table_model(c, None)['empty']
    stripped = deepcopy(c)
    stripped['GuideTargets'] = []
    assert (
        table_model(stripped, 'AKANE')['empty']
        and not table_model(stripped, 'AKANE')['rows']
    )


def test_source_exceptions_ranges_and_shared_notes_are_not_lost():
    c = load_extended_catalog()
    model = table_model(c, 'NITSA')
    assert model['notes'] and all(
        not x['note'] for r in model['rows'] for x in r['cells']
    )
    p = next(p for p in c['Profiles'] if p['CharacterID'] == 'AKANE')
    row = next(
        r for r in c['GuideTargets'] if r['BuildProfileID'] == p['BuildProfileID']
    )
    row['RetrievedAtUTC'] = '2099-01-02T00:00:00Z'
    row['Minimum'] = '150'
    row['RangeUpper'] = '210'
    row['Unit'] = 'PERCENT_POINTS'
    model = table_model(c, 'AKANE', p['BuildProfileID'])
    cell = next(r for r in model['rows'] if r['stat_id'] == row['StatID'])['cells'][0]
    assert cell['value'] == '150 bis 210 %' and '02.01.2099' in cell['source_note']


@pytest.mark.parametrize(
    'raw,formatted',
    [
        ('2600', '2.600'),
        ('20000', '20.000'),
        ('1200.5', '1.200,5'),
        ('0', '0'),
        (None, 'unbekannt'),
    ],
)
def test_german_presentation_does_not_change_raw_number(raw, formatted):
    assert number(raw) == formatted
