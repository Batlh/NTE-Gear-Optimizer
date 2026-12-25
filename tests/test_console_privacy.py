import json
from nte_gear_optimizer_app.diagnostic_trace import InputTrace
from nte_gear_optimizer_app.debug_journal import DebugJournal, JSON_MARKER
from types import SimpleNamespace


def test_console_trace_and_summary_have_counts_but_no_item_values_or_names(tmp_path):
    class Widget:
        text = 'PRIVATE_PLAN_NAME — ANG 42 / LP 560'
        _nte_diagnostic_label = 'Konsolenmodul'
        uid = 1
        disabled = False
        opacity = 1
        height = 48
        width = 48
        parent = None

    w = Widget()
    app = SimpleNamespace(inputs={}, white_box=object(), root_box=w, root_window=None)
    log = DebugJournal(tmp_path)
    trace = InputTrace(app, lambda row: log.emit(row['event'], widget=row['widget']))
    trace.emit('touch_target', widget=trace.describe(w))
    log.emit('console_drag_start')
    log.emit('console_drop_rejected', reason='Feld belegt')
    log.emit('performance', operation='console_action_first_frame', duration_ms=12)
    txt = log.report({}, {})
    data = json.loads(txt.split(JSON_MARKER)[1])
    assert 'PRIVATE_PLAN_NAME' not in txt and 'ANG 42' not in txt
    assert data['console_summary']['drag_count'] == 1
    assert data['console_summary']['rejected_reasons'] == ['Feld belegt']
    assert data['console_summary']['action_frame_ms'] == [12]


def test_both_reports_redact_plan_name_ime_per_2d2_contract(
    tmp_path,
):
    journal = DebugJournal(tmp_path)
    journal.emit('console_private_input', focused=True)
    journal.emit('sdl_input_raw', text='PRIVATE_PLAN_NAME', action='commit')
    journal.emit('console_private_input', focused=False)
    journal.emit(
        'android_input_connection', text='PRIVATE_PLAN_NAME', method='commitText'
    )
    short = journal.report({}, {}, full=False)
    full = journal.report({}, {}, full=True)
    assert 'PRIVATE_PLAN_NAME' not in short
    # 2D-2 step2 explicitly supersedes the older full-report exception.
    assert 'PRIVATE_PLAN_NAME' not in full
    assert 'commitText' in short


def test_ordinary_input_ime_remains_in_short_report(tmp_path):
    journal = DebugJournal(tmp_path)
    journal.emit('sdl_input_raw', private=False, text='2560.5', action='commit')
    assert '2560.5' in journal.report({}, {}, full=False)


def test_numeric_diagnostics_remain_complete_after_private_name_in_same_session(
    tmp_path,
):
    journal = DebugJournal(tmp_path)
    journal.emit('console_private_input', focused=True)
    journal.emit('sdl_input_raw', private=True, arg_lengths=[17], action='textinput')
    journal.emit('console_private_input', focused=False)
    journal.emit(
        'sdl_input_raw', private=False, args=['12345.6789'], action='textinput'
    )
    for full in [False, True]:
        assert '12345.6789' in journal.report({}, {}, full=full)


def test_saved_comparison_banner_is_private_even_in_upgrade_logs(tmp_path):
    journal = DebugJournal(tmp_path)
    secret = 'PRIVATE_SAVED_COMPARISON_NAME'
    journal.emit('storage_notice', message='Vergleich gespeichert: ' + secret)
    journal.emit('sdl_input_raw', private=False, text='2560.5', action='commit')
    for full in [False, True]:
        report = journal.report({}, {}, full=full)
        assert secret not in report
        assert '2560.5' in report
        payload = json.loads(report.split(JSON_MARKER)[1])
        rows = [r for r in payload['events'] if r['event'] == 'storage_notice']
        assert rows[0]['message_length'] == len('Vergleich gespeichert: ' + secret)
    assert any(secret in r.get('message', '') for r in journal.events())
