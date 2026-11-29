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
    # Android's official localization guide requires the property plus a
    # framework restart. Emulator -prop did NOT update Configuration (en-US).
    # This root belongs only to the disposable AVD, never the local OS/device.
    adb('root')
    adb('wait-for-device')
    assert adb('shell', 'id', '-u') == '0'
    adb('shell', 'settings', 'put', 'system', 'system_locales', 'de-DE')
    adb('shell', 'setprop', 'persist.sys.locale', 'de-DE')
    adb('shell', 'stop')
    time.sleep(5)
    adb('shell', 'start')
    deadline = time.monotonic() + 100
    after = ''
    while time.monotonic() < deadline:
        try:
            after = adb('shell', 'am', 'get-config')
            if 'de-rDE' in after or 'de-DE' in after:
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
