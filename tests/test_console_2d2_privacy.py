"""Private editor capture versus unchanged numeric observations."""

import json
from types import SimpleNamespace
from test_app_2a7_native_mirror import setup, row
from nte_gear_optimizer_app.ime_trace import ImeTrace


def test_private_mirror_retains_actual_text_but_never_journals_it():
    mirror, widget, contexts, _ = setup()
    logs = []
    mirror.emit = lambda event, **fields: logs.append((event, fields))
    widget._nte_textual = True
    widget.text = 'Geheimer Plan ÄÖÜ'
    mirror.send_context()
    mirror.apply(row(widget, 1, 'Geheimer Vergleich ß'))
    assert contexts[-1][2] == 'Geheimer Plan ÄÖÜ'
    assert widget.text == 'Geheimer Vergleich ß'
    assert 'Geheimer' not in json.dumps(logs, ensure_ascii=False)
    assert all(value['private'] for _, value in logs)
    widget._nte_textual = False
    mirror.send_context()
    assert logs[-1][1]['text'] == widget.text


def test_sdl_private_arguments_removed_at_capture_numeric_unchanged():
    private = [True]
    logs = []
    window = SimpleNamespace(bind=lambda **kw: None, unbind=lambda **kw: None)
    trace = ImeTrace(
        window,
        lambda event, **kw: logs.append((event, kw)),
        private_input=lambda: private[0],
    )
    trace.sdl('textedit', ['Einmaliger Planname ü', 0, 20])
    assert 'Planname' not in json.dumps(logs, ensure_ascii=False)
    assert logs[-1][1]['private'] is True
    private[0] = False
    trace.sdl('textinput', ['123,45'])
    assert logs[-1][1]['args'] == ['123,45']


def test_upgrade_report_masks_legacy_inputs_but_preserves_new_numbers(tmp_path):
    from nte_gear_optimizer_app.debug_journal import DebugJournal

    old = DebugJournal(tmp_path)
    secret = 'LEGACY_PRIVATE_NAME_Äß'
    old.emit('native_editor_context', text=secret, token=1)
    old.emit(
        'android_input_connection',
        args=[secret],
        before={'text': secret},
        after={'text': secret},
        returned=secret,
    )
    old.emit(
        'focus', widget={'class': 'DesignTextInput', 'field': None, 'label': secret}
    )
    new = DebugJournal(tmp_path)
    new.emit('native_editor_context', private=False, text='123,456', token=2)
    for full in [False, True]:
        report = new.report({}, {}, full=full)
        assert secret not in report
        assert '123,456' in report
    # Sanitization never rewrites or deletes the existing source evidence.
    assert any(row.get('text') == secret for row in new.events())


def test_ci_observation_private_capture_keeps_probe_result_and_numeric_fields(tmp_path):
    from copy import deepcopy
    from nte_gear_optimizer_app.android_ci import input_connection_journal_fields
    from nte_gear_optimizer_app.debug_journal import DebugJournal

    private = {
        'nonce': 'synthetic-nonce',
        'native_state': {
            'text': 'PRIVATE_CI_PLAN_Äß',
            'selectionStart': 18,
            'selectionEnd': 18,
            'composingStart': -1,
            'composingEnd': -1,
        },
    }
    original = deepcopy(private)
    observed = input_connection_journal_fields(private, True)
    assert private == original  # Actual emulator verification retains exact evidence.
    assert 'text' not in observed['native_state']
    assert observed['native_state']['text_length'] == len(
        private['native_state']['text']
    )
    assert observed['native_state']['selectionStart'] == 18
    numeric = {
        'nonce': 'numeric',
        'native_state': {'text': '-123,456', 'selectionStart': 8},
    }
    numbers = input_connection_journal_fields(numeric, False)
    assert numbers['native_state'] == numeric['native_state']
    journal = DebugJournal(tmp_path)
    journal.emit('ci_input_connection_result', **observed)
    journal.emit('ci_input_connection_result', **numbers)
    for full in [False, True]:
        report = journal.report({}, {}, full=full)
        assert private['native_state']['text'] not in report
        assert '-123,456' in report


def test_legacy_ci_observation_is_redacted_only_in_export(tmp_path):
    from nte_gear_optimizer_app.debug_journal import DebugJournal

    journal = DebugJournal(tmp_path)
    secret = 'LEGACY_CI_COMPARE_Äß'
    journal.emit(
        'ci_input_connection_result',
        native_state={'text': secret, 'selectionStart': 18},
    )
    for full in [False, True]:
        assert secret not in journal.report({}, {}, full=full)
    assert any(
        row.get('native_state', {}).get('text') == secret for row in journal.events()
    )
