"""A dead PID or failed screenshot must not erase the primary CI failure."""

import importlib.util
import json
from pathlib import Path


def production():
    path = Path(__file__).parents[1] / 'tools/native_failure_capture.py'
    spec = importlib.util.spec_from_file_location('nte_ci_failure_capture', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.capture_android_failure


def test_dead_process_still_collects_system_exit_and_screen_preserving_result(tmp_path):
    original = b'{"status":"FAIL","failure":"original cause"}'
    (tmp_path / 'result.json').write_bytes(original)
    calls = []

    def adb(*args):
        calls.append(args)
        return 'original crash evidence: äöüß–'

    def unavailable():
        raise AssertionError('App process not running or ambiguous')

    result = production()(
        tmp_path, adb, lambda: b'PNG_TEST_BYTES', unavailable, unavailable
    )
    assert result['status'] == 'PARTIAL'
    assert (tmp_path / 'result.json').read_bytes() == original
    assert (tmp_path / 'failure_native_screen.png').read_bytes() == b'PNG_TEST_BYTES'
    assert 'äöüß–' in (tmp_path / 'system_logcat.txt').read_text(encoding='utf-8')
    assert (tmp_path / 'app_exit_info.txt').exists()
    assert any('exit-info' in args for args in calls)
    assert 'App process not running' in (tmp_path / 'app_logcat.txt.error').read_text(
        encoding='utf-8'
    )


def test_one_broken_diagnostic_does_not_prevent_independent_captures(tmp_path):
    def adb(*args):
        if args[0] == 'logcat':
            raise RuntimeError('diagnostic transport failure')
        return 'EXIT_INFO_AVAILABLE'

    def screenshot():
        raise RuntimeError('screencap unavailable')

    result = production()(
        tmp_path, adb, screenshot, lambda: 'APP_LOG_AVAILABLE', lambda: []
    )
    assert result['status'] == 'PARTIAL'
    assert (tmp_path / 'app_exit_info.txt').read_text(
        encoding='utf-8'
    ) == 'EXIT_INFO_AVAILABLE'
    assert (tmp_path / 'app_logcat.txt').read_text(
        encoding='utf-8'
    ) == 'APP_LOG_AVAILABLE'
    assert (tmp_path / 'private_debug_capture.txt').exists()
    assert (
        json.loads(
            (tmp_path / 'diagnostic_capture_report.json').read_text(encoding='utf-8')
        )
        == result
    )
