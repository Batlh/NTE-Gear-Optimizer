"""The failure capture never needs a live Android process to retain evidence."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace


def capture():
    path = Path(__file__).parents[1] / 'tools/android_failure_diagnostics.py'
    spec = importlib.util.spec_from_file_location('d5c_android_diagnostics', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.capture_android_diagnostics


def test_missing_pid_still_retains_system_crash_and_capture_failure(tmp_path):
    def missing():
        raise AssertionError('App process absent')

    calls = []
    ui = SimpleNamespace(
        app_logs=missing,
        collect_private_debug=missing,
        adb=lambda *args: calls.append(args) or 'FATAL EXCEPTION: original crash',
    )
    result = capture()(ui, tmp_path)
    assert not result['live_app_logs_captured']
    assert not result['private_debug_captured']
    assert result['fallback_system_log_captured']
    assert calls == [('logcat', '-d', '-t', '6000')]
    assert (tmp_path / 'app_logcat.txt').read_text(
        encoding='utf-8'
    ) == 'FATAL EXCEPTION: original crash'
    assert result['errors']['live_app_log'] == 'App process absent'


def test_successful_capture_keeps_live_process_requirement(tmp_path):
    ui = SimpleNamespace(
        app_logs=lambda: 'original process log', collect_private_debug=lambda: None
    )
    result = capture()(ui, tmp_path)
    assert result['live_app_logs_captured'] and result['private_debug_captured']
    assert not result['fallback_system_log_captured'] and not result['errors']
