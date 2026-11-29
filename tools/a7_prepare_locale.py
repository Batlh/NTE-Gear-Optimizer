"""Official locale-test procedure, isolated Android CI emulator only."""

import os, subprocess, time


def prepare_locale():
    assert os.environ.get('GITHUB_ACTIONS') == 'true'

    def adb(*args):
        return subprocess.check_output(
            ['adb', *args], text=True, encoding='utf-8', errors='replace', timeout=40
        ).strip()

    serial = adb('get-serialno')
    assert serial.startswith('emulator-'), 'Never change a physical device locale'
    assert adb('shell', 'getprop', 'ro.kernel.qemu') == '1'
    before = adb('shell', 'am', 'get-config')
    if ('de-rDE' in before or 'de-DE' in before) and adb(
        'shell', 'pm', 'path', 'com.android.settings'
    ).startswith('package:'):
        return {
            'serial': serial,
            'before': before,
            'after': before,
            'property': adb('shell', 'getprop', 'persist.sys.locale'),
            'status': 'ALREADY_GERMAN_NO_RESTART',
            'scope': 'Actual Android config and package manager ready; no framework restart after app installation',
        }
    # Android's official localization guide requires the property plus a
    # framework restart. Emulator -prop did NOT update Configuration (en-US).
    # This root belongs only to the disposable AVD, never the local OS/device.
    adb('root')
    adb('wait-for-device')
    assert adb('shell', 'id', '-u') == '0'
    adb('shell', 'settings', 'put', 'system', 'system_locales', 'de-DE')
    adb('shell', 'setprop', 'persist.sys.locale', 'de-DE')
    # Full guest boot gives a genuine boot_completed barrier. Restarting
    # only zygote left Activity/PackageManager transiently unavailable even
    # after Configuration and a built-in package were queryable.
    adb('unroot')
    adb('wait-for-device')
    adb('reboot')
    adb('wait-for-device')
    deadline = time.monotonic() + 180
    after = ''
    while time.monotonic() < deadline:
        try:
            if adb('shell', 'getprop', 'sys.boot_completed') != '1':
                time.sleep(2)
                continue
            after = adb('shell', 'am', 'get-config')
            if ('de-rDE' in after or 'de-DE' in after) and adb(
                'shell', 'pm', 'path', 'com.android.settings'
            ).startswith('package:'):
                break
        except subprocess.CalledProcessError:
            pass
        time.sleep(2)
    else:
        raise AssertionError(('Actual Android Configuration not German', after))
    adb('shell', 'input', 'keyevent', '224')
    adb('shell', 'input', 'keyevent', '82')
    return {
        'serial': serial,
        'before': before,
        'after': after,
        'property': adb('shell', 'getprop', 'persist.sys.locale'),
        'scope': 'Disposable CI AVD only; actual app Resources locale is separately asserted',
        'source': 'https://developer.android.com/guide/topics/resources/localization#testing',
    }


if __name__ == '__main__':
    import json
    from pathlib import Path

    result = prepare_locale()
    out = Path('build/a7_locale_setup.json')
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('x', encoding='utf-8', newline='\n') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
