import pytest
from types import SimpleNamespace
from nte_gear_optimizer.numbers import ValueUnavailable
from nte_gear_optimizer_app import texts as T
from nte_gear_optimizer_app.viewmodel import (
    normalize,
    numeric_hint,
    normalize_field,
    negative_policy,
    finish_numeric_edit,
)
from test_viewmodel import ready_model


@pytest.mark.parametrize(
    'raw, expected',
    [
        ('2560.', '2560'),
        ('2560,', '2560'),
        ('.6', '0.6'),
        (',6', '0.6'),
        ('-.5', '-0.5'),
        ('-,5', '-0.5'),
    ],
)
def test_commit_edge_decimal(raw, expected):
    assert normalize(raw) == expected
    widget = SimpleNamespace(text=raw)
    finish_numeric_edit(widget, True)
    assert widget.text == raw
    finish_numeric_edit(widget, False)
    assert widget.text == expected.replace('.', ',')


@pytest.mark.parametrize('raw', ['15.', '2560.', '.', ',', '-', '-.', '-,', '.6'])
def test_in_progress_is_not_invalid(raw):
    assert 'Ungültig' not in numeric_hint(raw, editing=True)
    if raw in ('.', ',', '-', '-.', '-,'):
        assert numeric_hint(raw, editing=True) == ''
        assert numeric_hint(raw, editing=False)


@pytest.mark.parametrize('raw', ['.', '-', '1.2.3'])
def test_invalid_commit_is_local(raw):
    with pytest.raises(ValueUnavailable):
        normalize(raw)
    assert numeric_hint(raw, editing=False)


@pytest.mark.parametrize('group', ['current', 'x', 'y'])
@pytest.mark.parametrize('field', list(T.FIELD_LABELS))
def test_field_domains(group, field):
    if field == 'WhitePanelBase':
        group = 'white'
    assert normalize_field(group, field, '1.5') == '1.5'
    assert normalize_field(group, field, '') is None
    item_fields = {
        'ScaleDirect',
        'ScalingPercentPP',
        'UniversalPP',
        'ElementPP',
        'SkillPP',
        'OtherPP',
        'ReductionPP',
        'CritRatePP',
        'CritDamagePP',
        'Break',
        'ExtraBreakBuff',
        'CycleIntensity',
        'HealingPP',
        'ShieldPP',
    }
    expected = (
        'NO'
        if (group in ('x', 'y') and field in item_fields)
        or field == 'WhitePanelBase'
        or (group == 'current' and field == 'ScaleDirect')
        else 'OPEN'
    )
    assert negative_policy(group, field) == expected
    if expected == 'NO':
        with pytest.raises(ValueUnavailable):
            normalize_field(group, field, '-15')
        assert (
            numeric_hint('-15', group=group, field=field)
            == 'Wert kann nicht negativ sein'
        )
    else:
        assert normalize_field(group, field, '-15') == '-15'
        assert numeric_hint('-15', group=group, field=field) == 'Vorzeichen ungeprüft'


def test_negative_part_cannot_produce_impossible_scale_but_other_deltas_remain():
    vm = ready_model()
    vm.item_y['ScaleDirect'] = '-15'
    result = vm.calculate()
    assert result['engine']['Verdict'] is None
    assert 'Wert kann nicht negativ sein' in result['errors'].values()
    assert result['part_deltas']['UniversalPP'] is not None


def test_irrelevant_negative_part_does_not_block_active_output():
    vm = ready_model()
    vm.item_y['CritRatePP'] = '-15'
    assert vm.calculate()['engine']['Verdict'] == 'BETTER'


def test_open_total_bonus_is_allowed_without_global_gate():
    assert negative_policy('current', 'ReductionPP') == 'OPEN'
    assert normalize_field('current', 'ReductionPP', '-1') == '-1'


@pytest.mark.parametrize('side', ['x', 'y'])
def test_negative_item_percentage_is_missing_for_white_input_dependency(side):
    vm = ready_model()
    vm.item_x['ScalingPercentPP'] = '0'
    vm.item_y['ScalingPercentPP'] = '10'
    assert vm.needs_white_base()
    vm.set_value(side, 'ScalingPercentPP', '-1')
    assert not vm.needs_white_base()
    assert vm.calculate()['engine']['Verdict'] is None
    vm.set_value(side, 'ScalingPercentPP', '1')
    assert vm.needs_white_base()


@pytest.mark.parametrize(
    'raw, hint', [('80', ''), ('-15', 'Wert kann nicht negativ sein'), ('', '')]
)
def test_integer_level_sign_policy_is_centrally_applied(raw, hint):
    from nte_gear_optimizer_app.viewmodel import ark_level_hint

    assert negative_policy('level', 'ArkLevel') == 'NO'
    assert ark_level_hint(raw) == hint
