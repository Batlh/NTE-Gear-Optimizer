import pytest
from nte_gear_optimizer_app.input_diagnostics import field_record
from nte_gear_optimizer_app.numeric_domains import SIGN_DOMAINS
from nte_gear_optimizer_app.viewmodel import numeric_hint, ark_level_hint


@pytest.mark.parametrize('key', list(SIGN_DOMAINS))
def test_journal_and_ui_match_per_field_sign_contract(key):
    value = '-15'
    row = field_record(key, value)
    expected = (
        ark_level_hint(value)
        if key[0] == 'level'
        else numeric_hint(value, group=key[0], field=key[1])
    )
    assert row['raw'] == value and row['hint'] == expected
    if SIGN_DOMAINS[key]['negative'] == 'OPEN':
        assert row['hint'] == 'Vorzeichen ungeprüft'
        assert row['normalized'] == '-15' and row['accepted']
    else:
        assert row['hint'] == 'Wert kann nicht negativ sein'
        assert row['normalized'] is None and not row['accepted']


def test_editing_and_committed_hint_both_follow_visible_state_without_rewriting_raw():
    key = ('current', 'CycleIntensity')
    assert field_record(key, '-', editing=True)['hint'] == ''
    committed = field_record(key, '-', editing=False)
    assert committed['hint'] and committed['normalized'] is None
    assert committed['raw'] == '-'
    assert field_record(key, '1,5')['normalized'] == '1.5'


@pytest.mark.parametrize('raw', ['80.8', '80,8', '80 8', '80ü8', '😀'])
def test_invalid_level_is_reported_without_silent_native_character_filtering(raw):
    row = field_record(('level', 'ArkLevel'), raw)
    assert row['raw'] == raw and row['hint'] == ark_level_hint(raw)
    assert row['normalized'] is None and not row['accepted']
