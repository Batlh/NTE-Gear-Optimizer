"""Locale helper must never address a physical phone or a local host."""

import importlib.util
from pathlib import Path
import pytest


def helper():
    spec = importlib.util.spec_from_file_location(
        'a7_locale_test', Path(__file__).parents[1] / 'tools/a7_prepare_locale.py'
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_local_process_fails_before_any_adb(monkeypatch):
    m = helper()
    monkeypatch.delenv('GITHUB_ACTIONS', raising=False)
    monkeypatch.setattr(
        m.subprocess, 'check_output', lambda *a, **k: pytest.fail('Local ADB call')
    )
    with pytest.raises(AssertionError):
        m.prepare_locale()


@pytest.mark.parametrize(
    'serial,qemu', [('SAMSUNG_PHYSICAL', '1'), ('emulator-5554', '0')]
)
def test_rejects_physical_or_non_qemu_before_root(monkeypatch, serial, qemu):
    m = helper()
    monkeypatch.setenv('GITHUB_ACTIONS', 'true')
    calls = []

    def adb(args, **kwargs):
        calls.append(args[1:])
        assert 'root' not in args and 'setprop' not in args
        return serial if args[1:] == ['get-serialno'] else qemu

    monkeypatch.setattr(m.subprocess, 'check_output', adb)
    with pytest.raises(AssertionError):
        m.prepare_locale()
    assert len(calls) <= 2


def test_exact_locale_restart_and_independent_config_check(monkeypatch):
    m = helper()
    monkeypatch.setenv('GITHUB_ACTIONS', 'true')
    monkeypatch.setattr(m.time, 'sleep', lambda n: None)
    calls = []

    def adb(args, **kwargs):
        a = args[1:]
        calls.append(a)
        if a == ['get-serialno']:
            return 'emulator-5554'
        if a == ['shell', 'getprop', 'ro.kernel.qemu']:
            return '1'
        if a == ['shell', 'id', '-u']:
            return '0'
        if a == ['shell', 'am', 'get-config']:
            return 'config: en-rUS' if len(calls) == 3 else 'config: de-rDE'
        if a == ['shell', 'getprop', 'sys.boot_completed']:
            return '1'
        if a == ['shell', 'pm', 'path', 'com.android.settings']:
            return 'package:/system/priv-app/Settings/Settings.apk'
        if a == ['shell', 'getprop', 'persist.sys.locale']:
            return 'de-DE'
        return ''

    monkeypatch.setattr(m.subprocess, 'check_output', adb)
    r = m.prepare_locale()
    assert 'en-rUS' in r['before'] and 'de-rDE' in r['after']
    assert (
        calls.index(['shell', 'setprop', 'persist.sys.locale', 'de-DE'])
        < calls.index(['unroot'])
        < calls.index(['reboot'])
    )
    assert ['shell', 'stop'] not in calls and ['shell', 'start'] not in calls


def test_already_german_never_restarts_installed_app_framework(monkeypatch):
    m = helper()
    monkeypatch.setenv('GITHUB_ACTIONS', 'true')
    calls = []

    def adb(args, **kwargs):
        a = args[1:]
        calls.append(a)
        assert 'root' not in a and 'stop' not in a and 'start' not in a
        if a == ['get-serialno']:
            return 'emulator-5554'
        if a == ['shell', 'getprop', 'ro.kernel.qemu']:
            return '1'
        if a == ['shell', 'am', 'get-config']:
            return 'config: de-rDE'
        if a == ['shell', 'pm', 'path', 'com.android.settings']:
            return 'package:/system/Settings.apk'
        if a == ['shell', 'getprop', 'persist.sys.locale']:
            return 'de-DE'
        raise AssertionError(a)

    monkeypatch.setattr(m.subprocess, 'check_output', adb)
    assert m.prepare_locale()['status'] == 'ALREADY_GERMAN_NO_RESTART'
