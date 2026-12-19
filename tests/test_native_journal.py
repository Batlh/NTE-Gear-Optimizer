"""Adversarial journal-transfer regressions; no local adb, Kivy or UI."""

import importlib.util
import json
from pathlib import Path
from subprocess import CompletedProcess

import pytest

SPEC = importlib.util.spec_from_file_location(
    'native_journal', Path(__file__).parents[1] / 'tools/native_journal.py'
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
PKG = 'io.github.batlh.nte_gear_optimizer'


def encoded(seq, session='current', **data):
    return (
        json.dumps(
            {'seq': seq, 'session': session, 'event': 'performance', **data},
            ensure_ascii=False,
        )
        + '\n'
    ).encode('utf-8')


def reader(files, listing=None, listing_rc=0):
    calls = []

    def run(args, *, capture_output):
        assert capture_output and args[:4] == ['adb', 'exec-out', 'run-as', PKG]
        calls.append(args)
        if args[4] == 'ls':
            names = (
                listing if listing is not None else ('\n'.join(files) + '\n').encode()
            )
            return CompletedProcess(args, listing_rc, names, b'')
        assert args[4] == 'cat'
        return CompletedProcess(args, 0, files[Path(args[5]).name], b'')

    return run, calls


def test_missing_optional_rotation_is_not_requested(tmp_path):
    raw = encoded(1)
    run, calls = reader({'events_0.jsonl': raw})
    assert MODULE.read_journal(PKG, tmp_path, runner=run) == [json.loads(raw)]
    assert len(calls) == 2 and calls[-1][-1].endswith('/events_0.jsonl')
    assert (tmp_path / 'events_0.jsonl').read_bytes() == raw
    assert (
        json.loads((tmp_path / 'journal_transfer.json').read_text())['status'] == 'PASS'
    )


def test_adb_zero_with_cat_error_is_never_accepted_as_evidence(tmp_path):
    raw = b'cat: files/nte_debug/logs/events_2.jsonl: No such file or directory\n'
    run, _ = reader({'events_2.jsonl': raw, 'events_0.jsonl': encoded(1)})
    with pytest.raises(RuntimeError, match='Invalid journal events_2.jsonl, line 1'):
        MODULE.read_journal(PKG, tmp_path, runner=run)
    assert (tmp_path / 'events_2.jsonl').read_bytes() == raw
    assert (
        json.loads((tmp_path / 'journal_transfer.json').read_text())['status'] == 'FAIL'
    )


def test_previous_session_cannot_supply_current_sequence_metrics(tmp_path):
    run, _ = reader(
        {
            'events_2.jsonl': encoded(1, 'previous', duration_ms=1),
            'events_1.jsonl': encoded(1, duration_ms=150),
            'events_0.jsonl': encoded(2, duration_ms=160),
        }
    )
    rows = MODULE.read_journal(PKG, tmp_path, runner=run)
    assert [r['duration_ms'] for r in rows] == [150, 160]
    proof = json.loads((tmp_path / 'journal_transfer.json').read_text())
    assert proof['previous_session_rows'] == 1 and proof['current_session_rows'] == 2


def test_malformed_existing_event_fails_with_line_number(tmp_path):
    run, _ = reader({'events_0.jsonl': encoded(1) + b'not-json\n'})
    with pytest.raises(RuntimeError, match='events_0.jsonl, line 2'):
        MODULE.read_journal(PKG, tmp_path, runner=run)


def test_unterminated_snapshot_is_not_silently_truncated(tmp_path):
    run, _ = reader({'events_0.jsonl': encoded(1).rstrip(b'\n')})
    with pytest.raises(RuntimeError, match='Incomplete JSONL'):
        MODULE.read_journal(PKG, tmp_path, runner=run)


def test_missing_active_file_never_passes(tmp_path):
    run, calls = reader({'events_1.jsonl': encoded(1)})
    with pytest.raises(RuntimeError, match='Active application journal is missing'):
        MODULE.read_journal(PKG, tmp_path, runner=run)
    assert len(calls) == 1


def test_unicode_line_separator_inside_json_string_survives(tmp_path):
    raw = encoded(1, text='Kiwi\u2028Text') + b'\n' + encoded(2)
    run, _ = reader({'events_0.jsonl': raw})
    rows = MODULE.read_journal(PKG, tmp_path, runner=run)
    assert len(rows) == 2 and rows[0]['text'] == 'Kiwi\u2028Text'


def test_nonzero_listing_fails_even_with_plausible_stdout(tmp_path):
    run, _ = reader({'events_0.jsonl': encoded(1)}, listing_rc=1)
    with pytest.raises(RuntimeError, match='Cannot list'):
        MODULE.read_journal(PKG, tmp_path, runner=run)


def test_duplicate_current_sequence_is_ambiguous(tmp_path):
    run, _ = reader({'events_1.jsonl': encoded(1), 'events_0.jsonl': encoded(1)})
    with pytest.raises(RuntimeError, match='Ambiguous duplicate'):
        MODULE.read_journal(PKG, tmp_path, runner=run)
