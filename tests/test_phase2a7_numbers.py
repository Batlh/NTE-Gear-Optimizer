"""REQ-PH2A7-S1: explicit decimal input, commit and field-local failures."""

import csv
from pathlib import Path
from types import SimpleNamespace
import pytest
from nte_gear_optimizer_app.viewmodel import (
    normalize,
    numeric_hint,
    finish_numeric_edit,
    ark_level_hint,
)
from nte_gear_optimizer.numbers import ValueUnavailable

CASES = list(
    csv.DictReader(
        (Path(__file__).parent / 'fixtures/phase2a7_numbers.tsv').open(
            encoding='utf-8'
        ),
        delimiter='\t',
    )
)


@pytest.mark.parametrize('row', CASES)
def test_contract_numeric_matrix_and_visible_commit(row):
    raw = row['Raw']
    widget = SimpleNamespace(text=raw)
    finish_numeric_edit(widget, True)
    assert widget.text == raw, 'Composing text must not be rewritten'
    if row['Valid'] == '1':
        assert normalize(raw) == (
            None if row['Canonical'] == 'NULL' else row['Canonical']
        )
    else:
        with pytest.raises(ValueUnavailable):
            normalize(raw)
        assert numeric_hint(raw)
    finish_numeric_edit(widget, False)
    assert widget.text == row['Display']


def test_fraction_zero_is_never_lost_while_typing():
    widget = SimpleNamespace(text='')
    for part in '1.05':
        widget.text += part
        before = widget.text
        finish_numeric_edit(widget, True)
        assert widget.text == before
    finish_numeric_edit(widget, False)
    assert widget.text == '1,05' and normalize(widget.text) == '1.05'


@pytest.mark.parametrize('raw', ['2 560', '2\u00a0560', '2\u202f560', '1 234,5'])
def test_grouping_is_not_a_second_number_convention(raw):
    with pytest.raises(ValueUnavailable):
        normalize(raw)
    assert numeric_hint(raw)


@pytest.mark.parametrize('raw', ['80.8', '80,8', '80 8', '80ü8', '😀'])
def test_level_remains_integer_and_outside_decimal_committer(raw):
    assert ark_level_hint(raw)


def test_white_fixture_requires_explicit_current_part_percentage():
    from nte_gear_optimizer_app.viewmodel import ComparisonViewModel

    vm = ComparisonViewModel()
    vm.item_y['ScalingPercentPP'] = '10'
    assert not vm.needs_white_base(), 'Blank current part is UNKNOWN, never zero'
    vm.item_x['ScalingPercentPP'] = '0'
    assert vm.needs_white_base()
