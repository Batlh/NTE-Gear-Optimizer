"""A native stack trace must never enable itself in the delivered ARM app."""

import pytest

from nte_gear_optimizer_app.android_ci import enable_native_fault_trace


@pytest.mark.parametrize(
    'emulator,opted_in',
    [
        (False, False),
        (False, True),
        (True, False),
        (None, True),
        ('true', True),
        (True, 'true'),
        (1, True),
        (True, 1),
    ],
)
def test_native_fault_trace_requires_both_exact_gates(emulator, opted_in):
    calls = []
    assert (
        enable_native_fault_trace(emulator, opted_in, lambda **kw: calls.append(kw))
        is False
    )
    assert calls == []


def test_native_fault_trace_captures_all_threads_only_after_both_gates():
    calls = []
    assert enable_native_fault_trace(True, True, lambda **kw: calls.append(kw)) is True
    assert calls == [{'all_threads': True}]


def test_native_fault_trace_uses_retained_real_file_even_without_stderr_fileno(
    tmp_path,
):
    calls = []
    with (tmp_path / 'native_fault_trace.txt').open(
        'a', encoding='utf-8', newline='\n'
    ) as stream:

        def enable(**kwargs):
            import os

            assert os.fstat(kwargs['file'].fileno()).st_size == 0
            calls.append(kwargs)

        assert enable_native_fault_trace(True, True, enable, file=stream) is True
        assert calls == [{'file': stream, 'all_threads': True}]
        assert not stream.closed


def test_native_fault_trace_false_gate_does_not_inspect_or_open_file():
    class Unavailable:
        def fileno(self):
            raise AssertionError('An unapproved trace inspected a file')

    assert enable_native_fault_trace(False, True, file=Unavailable()) is False
