"""The CI reader must recognize real existing reports, never invent a field."""

import json
import pytest
from ci.phase2d2.report_contract import validate_report
from nte_gear_optimizer_app.debug_journal import DebugJournal, JSON_MARKER


@pytest.fixture
def reports(tmp_path):
    journal = DebugJournal(tmp_path)
    journal.emit('fixture', observation='synthetic diagnostic value')
    return {
        mode: journal.report({}, {}, full=mode == 'FULL') for mode in ('SHORT', 'FULL')
    }


@pytest.mark.parametrize('mode', ['SHORT', 'FULL'])
def test_real_existing_report_contracts(reports, mode):
    payload = validate_report(reports[mode].encode('utf-8'), mode)
    assert payload['format'] == 'NTE_DEBUG_V1'
    assert ('report_mode' in payload) is (mode == 'SHORT')


@pytest.mark.parametrize('mode', ['SHORT', 'FULL'])
def test_other_report_mode_is_not_accepted(reports, mode):
    other = 'FULL' if mode == 'SHORT' else 'SHORT'
    with pytest.raises(AssertionError):
        validate_report(reports[other], mode)


@pytest.mark.parametrize('mode', ['SHORT', 'FULL'])
def test_wrong_format_or_missing_payload_contract_is_not_accepted(reports, mode):
    heading, original = reports[mode].split(JSON_MARKER)
    for key, value in [
        ('format', 'OTHER'),
        ('device', []),
        ('state', None),
        ('events', None),
    ]:
        payload = json.loads(original)
        payload[key] = value
        with pytest.raises(AssertionError):
            validate_report(heading + JSON_MARKER + json.dumps(payload), mode)


@pytest.mark.parametrize('mode', ['SHORT', 'FULL'])
def test_private_name_detection_is_still_strict(reports, mode):
    with pytest.raises(AssertionError):
        validate_report(reports[mode], mode, ['synthetic diagnostic value'])
