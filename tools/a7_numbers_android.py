"""Actual CI Android numeric field matrix; no injected app/VM state."""

import os

os.environ['NTE_A3_OUTPUT_DIR'] = 'build/a7_numbers_android'
import json
import subprocess
import io
import tarfile
import zipfile
import time
import traceback
import hashlib
import a3_android_common as ui
from android_ime_state import current_editor_input_type
from a7_numeric_matrix import CASES

activity = 'io.github.batlh.nte_gear_optimizer/org.kivy.android.PythonActivity'
rows = []
result = {'status': 'PENDING'}


def wait_editor(key):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        s = ui.fresh()
        manager = ui.adb('shell', 'dumpsys', 'input_method')
        if (
            s['inputs'][key]['focus']
            and ui.read_ime_state(manager)['shown']
            and current_editor_input_type(manager) == 12290
        ):
            return s
    raise AssertionError('Actual numeric IME not ready: ' + key)


def enter(key, raw):
    rect, s = ui.reach(lambda s: s['inputs'][key]['rect'], lambda s: s['page_scroll'])
    ui.tap(rect, s)
    s = wait_editor(key)
    # A physical tap places the cursor at the tapped glyph, not at the end.
    # Use an actual Android End key before backspaces; never set widget state.
    ui.adb('shell', 'input', 'keyevent', '123')
    for _ in s['inputs'][key]['text']:
        ui.adb('shell', 'input', 'keyevent', '67')
    if raw:
        ui.adb('shell', 'input', 'text', raw)
    s = ui.fresh()
    assert s['inputs'][key]['text'] == raw, (key, raw, s['inputs'][key])
    return s


def check(key, row):
    s = enter(key, row['Raw'])
    assert not s['decimal_buttons']
    if row.get('TypingInvalid', row['Valid']) == '0':
        if row['Raw'] in ('.', '-'):
            assert s['inputs'][key]['hint'] == ''
        elif row['Valid'] == '0':
            assert s['inputs'][key]['hint']
    if key == 'current:ScaleDirect' and row['Raw'] == '2.560':
        assert '2,56' in s['inputs'][key]['hint']
        (ui.out / 'point_before_commit.png').write_bytes(
            subprocess.check_output(['adb', 'exec-out', 'screencap', '-p'])
        )
    ui.adb('shell', 'input', 'keyevent', '66')
    s = ui.fresh()
    assert not s['inputs'][key]['focus']
    assert s['inputs'][key]['text'] == row['Display'], (key, row, s['inputs'][key])
    if key == 'current:ScaleDirect' and row['Raw'] == '2.560':
        (ui.out / 'point_after_commit.png').write_bytes(
            subprocess.check_output(['adb', 'exec-out', 'screencap', '-p'])
        )
    rows.append(
        {
            'field': key,
            **row,
            'actual_display': s['inputs'][key]['text'],
            'field_hint': s['inputs'][key]['hint'],
            'status': 'PASS',
        }
    )


try:
    binding_path = ui.Path('build/a3_probe_apk.json')
    binding = (
        json.loads(binding_path.read_text(encoding='utf-8'))
        if binding_path.exists()
        else None
    )
    apk = (
        ui.Path(binding['apk'])
        if binding
        else next(ui.Path('emulator_apk').rglob('*.apk'))
    )
    with zipfile.ZipFile(apk) as archive:
        with tarfile.open(
            fileobj=io.BytesIO(archive.read('assets/private.tar')), mode='r:*'
        ) as package:
            metadata = json.load(package.extractfile('BUILD_METADATA.json'))
    prior = json.loads(
        ui.Path('build/emulator_touch/core_touch_result.json').read_text(
            encoding='utf-8'
        )
    )
    assert metadata['commit'] == prior['app_source_commit']
    if not binding:
        assert metadata['commit'] == os.environ['GITHUB_SHA']
    else:
        assert binding['test_driver_commit'] == os.environ['GITHUB_SHA']
        assert binding['metadata'] == metadata
    # Driver-only commits may reuse a native package only after the exact
    # staged runtime and native build-input manifest were independently bound.
    for relative, digest in metadata['files'].items():
        if relative.startswith(('nte_gear_optimizer/', 'nte_gear_optimizer_app/')):
            assert (
                hashlib.sha256((ui.Path('src') / relative).read_bytes()).hexdigest()
                == digest
            ), relative
    assert metadata['emulator_test_only'] is True
    keyboard = json.loads(
        ui.Path('build/emulator_touch/keyboard_setup.json').read_text(encoding='utf-8')
    )
    assert keyboard['selected'].startswith('com.google.android.inputmethod.latin/'), (
        keyboard
    )
    probe = {'metadata': metadata, 'keyboard': keyboard}

    from a7_prepare_locale import prepare_locale

    locale_setup = prepare_locale()
    ui.adb('shell', 'am', 'force-stop', 'io.github.batlh.nte_gear_optimizer')
    from c1_fixture_state import preserve_fixture_state

    preserve_fixture_state(ui, 'a7_numbers_android')
    ui.adb('logcat', '-c')
    ui.adb(
        'shell',
        'am',
        'start',
        '-n',
        activity,
        '--ez',
        'nte_ci_test',
        'true',
        '--ez',
        'nte_a3_cause',
        'true',
    )
    for _ in range(40):
        time.sleep(1)
        try:
            s = ui.state()
            break
        except AssertionError:
            pass
    else:
        raise AssertionError('No UI state')
    for title, value in [
        ('Leistungstyp', 'DAMAGE'),
        ('Skalierung', 'ANG'),
        ('Krit möglich?', 'FALSE'),
        ('Bruch relevant?', 'FALSE'),
        ('Zyklusreaktion', 'NONE'),
    ]:
        ui.choose(title, value)
    s = ui.fresh()
    ui.tap(s['next'], s)
    s = ui.fresh()
    s = enter('current:ScaleDirect', '1')
    ui.adb(
        'shell',
        'am',
        'start',
        '--activity-single-top',
        '-n',
        activity,
        '--ez',
        'nte_ci_locale_hint_probe',
        'true',
    )
    for _ in range(12):
        s = ui.fresh()
        locale = s['numeric_locale_probe']
        if locale.get('status') not in (None, 'NOT_REQUESTED'):
            break
    assert locale.get('status') in (
        'UNSUPPORTED_SDL_VIEW',
        'REQUESTED_SAMSUNG_UNVERIFIED',
    ), locale
    assert locale.get('system_locale', '').startswith('de'), locale
    ui.adb('shell', 'input', 'keyevent', '66')
    s = ui.fresh()
    for row in CASES:
        check('current:ScaleDirect', row)
    s = ui.fresh()
    ui.tap(s['next'], s)
    s = ui.fresh()
    assert s['step'] == 2
    for key in ['x:ScaleDirect', 'y:ScaleDirect']:
        for row in CASES:
            check(key, row)
    # Both percentages must be explicitly known and different. A blank
    # current-part percentage is UNKNOWN, not an implicit zero.
    enter('x:ScalingPercentPP', '0')
    ui.adb('shell', 'input', 'keyevent', '66')
    s = ui.fresh()
    enter('y:ScalingPercentPP', '10')
    ui.adb('shell', 'input', 'keyevent', '66')
    s = ui.fresh()
    assert s['comparison_inputs']['before']['ScalingPercentPP'] == '0'
    assert s['comparison_inputs']['after']['ScalingPercentPP'] == '10'
    assert s['input_visibility']['white:WhitePanelBase']['tree_visible'], s[
        'input_visibility'
    ]['white:WhitePanelBase']
    for row in CASES:
        check('white:WhitePanelBase', row)
    assert len(rows) == 4 * len(CASES)
    result = {
        'status': 'PASS',
        'apk_commit': probe['metadata']['commit'],
        'driver_commit': os.environ['GITHUB_SHA'],
        'matrix_rows': rows,
        'locale_probe': locale,
        'locale_setup': locale_setup,
        'runtime_files': metadata['files'],
        'native_build_inputs': metadata['build_inputs'],
        'keyboard': probe['keyboard'],
        'per_field_comma_buttons': 0,
        'source_fixture': 'tests/fixtures/phase2a7_numbers.tsv',
        'scope': 'Actual ADB field input and IME/Done; Samsung comma and device performance remain unverified',
    }
except Exception:
    result = {
        'status': 'FAIL',
        'failure': traceback.format_exc(),
        'completed_rows': rows,
    }
finally:
    (ui.out / 'result.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8', newline='\n'
    )
    (ui.out / 'logcat.txt').write_text(
        ui.adb('logcat', '-d'), encoding='utf-8', newline='\n'
    )
assert result['status'] == 'PASS', result
