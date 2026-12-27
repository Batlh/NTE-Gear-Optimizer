"""Actual menu taps and gestures; read-only native graphics/idle observations."""

import os

os.environ['NTE_A3_OUTPUT_DIR'] = 'build/a7_variants_android'
import json
import subprocess
import time
import traceback
import uuid
from android_ime_state import current_editor_input_type
import a3_android_common as ui
from ci_catalog_expectations import assert_complete_ark_choices
from nte_gear_optimizer_app.render_variants import VARIANT_LABELS, combination_key

PKG = 'io.github.batlh.nte_gear_optimizer'
ACTIVITY = PKG + '/org.kivy.android.PythonActivity'
records, gestures, idle_rows = [], [], []
direction_proofs = []
baseline_border_images = {}
failure = None
raw_fresh = ui.fresh
observed_initial_window = False

runtime_source = os.environ['GITHUB_SHA']


def wait_editor(key):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        state = idle()
        manager = ui.adb('shell', 'dumpsys', 'input_method')
        if (
            state['inputs'][key]['focus']
            and ui.read_ime_state(manager)['shown']
            and current_editor_input_type(manager) == 12290
        ):
            return state
    raise AssertionError('Actual signed-decimal editor not ready: ' + key)


def native_window_evidence(name):
    shot(name)
    for service in ('window', 'input', 'power'):
        (ui.out / (name + '_' + service + '.txt')).write_text(
            ui.adb('shell', 'dumpsys', service), encoding='utf-8', newline='\n'
        )
    (ui.out / (name + '_state.json')).write_text(
        json.dumps(ui.state(), ensure_ascii=False, indent=2),
        encoding='utf-8',
        newline='\n',
    )


def idle():
    global observed_initial_window
    if not observed_initial_window:
        observed_initial_window = True
        native_window_evidence('before_first_nonce')
    nonce = uuid.uuid4().hex
    ui.adb(
        'shell',
        'am',
        'start',
        '--activity-single-top',
        '-n',
        ACTIVITY,
        '--es',
        'nte_ci_idle_snapshot_nonce',
        nonce,
    )
    for _ in range(24):
        s = raw_fresh()
        p = s['performance_probe']
        if (
            p.get('idle_snapshot_nonce') == nonce
            and not p['scroll_active']
            and not p['active_contacts']
        ):
            return s
    raise AssertionError('No fresh idle observation')


def action(prefix):
    s = ui.fresh()
    labels = [x for x in s['debug']['buttons'] if x.startswith(prefix)]
    assert len(labels) == 1, (prefix, labels)
    rect, s = ui.reach(
        lambda s: s['debug']['buttons'][labels[0]], lambda s: s['debug_scroll']
    )
    ui.tap(rect, s)
    return idle()


def menu():
    s = idle()
    ui.tap(s['debug_button'], s)
    s = idle()
    assert s.get('debug'), s
    return action('Grafik-Diagnose')


def set_flags(wanted):
    s = menu()
    for name in VARIANT_LABELS:
        state = s['render_variants']
        if state['flags'][name] != (name in wanted):
            s = action(VARIANT_LABELS[name])
            state = s['render_variants']
            assert (
                state['flags'][name] == (name in wanted) and state['pending'] is None
            ), state
    s = action('Zurück')
    s = action('Schließen')
    state = s['render_variants']
    assert state['combination'] == combination_key(dict.fromkeys(wanted, True)), state
    assert not state['errors'], state
    return s


def shot(name):
    (ui.out / (name + '.png')).write_bytes(
        subprocess.check_output(['adb', 'exec-out', 'screencap', '-p'])
    )


def page(number):
    s = idle()
    while s['step'] != number:
        ui.tap(s['next'] if s['step'] < number else s['back'], s)
        s = idle()
    return s


def measure(area, combo, count=5):
    s = idle()
    original = s['comparison_inputs']
    before_result = s['result']
    before_ids = s['performance_probe']['input_ids']
    page_id = s['performance_probe']['page_id']
    measured = []
    shot(combo.replace('+', '_') + '_' + area + '_before')
    initial_position = s['modal']['scroll_y'] if area == 'ark' else s['scroll_y']
    initial_reverse = initial_position < 0.5
    for index in range(count):
        old_ids = {g['touch_id'] for g in s['performance_probe']['gestures']}
        view = s['modal']['scroll'] if area == 'ark' else s['page_scroll']
        position = s['modal']['scroll_y'] if area == 'ark' else s['scroll_y']
        reverse = initial_reverse if index % 2 == 0 else not initial_reverse
        ui.swipe(view, s, reverse=reverse)
        s = idle()
        after_position = s['modal']['scroll_y'] if area == 'ark' else s['scroll_y']
        delta = after_position - position
        assert delta > 0.000001 if reverse else delta < -0.000001, (
            area,
            index,
            position,
            after_position,
            reverse,
        )
        direction_proofs.append(
            {
                'area': area,
                'combination': combo,
                'index': index,
                'reverse': reverse,
                'before': position,
                'after': after_position,
            }
        )
        assert s['comparison_inputs'] == original
        assert s['result'] == before_result
        assert s['performance_probe']['page_id'] == page_id
        assert s['performance_probe']['input_ids'] == before_ids
        state = s['render_variants']
        assert state['combination'] == combo and not state['errors'], state
        current = [
            g
            for g in s['performance_probe']['gestures']
            if g['touch_id'] not in old_ids
            and g.get('status') == 'MEASURED_GL_FLIP_PROXY'
            and (
                str(g['scroll']).startswith('selector:')
                if area == 'ark'
                else g['scroll'] == area
            )
        ]
        assert current, (area, combo, 'No actual measured movement')
        for g in current:
            assert set(g['motion_phases']) == {'finger_down', 'inertia', 'last_200ms'}
            assert g['end_reason'] == 'PHYSICS_STOPPED_POSITION_FLIPPED'
            assert not g['physics_samples_truncated']
            assert g['motion_phases']['inertia']['physics_samples'] > 0
            assert g['variant_combination'] == combo, g
            inventory = g['frame_profile']['inventory']
            expected_page = {
                'step1': 1,
                'step2': 2,
                'step3': 3,
                'step4': 4,
                'ark': 'selector:Ark',
            }[area]
            assert inventory.get('page') == expected_page, (area, combo, inventory)
            types = inventory['instruction_types']
            assert types.get('ScissorPush', 0) == 0
            assert types.get('BorderImage', 0) > 0, 'Original rounded masks missing'
            head = g['frame_profile']['gesture_start_first10']
            assert head and len(head['frames']) == min(
                10, g['frame_profile']['frames_observed']
            )
            assert [r['frame'] for r in head['frames']] == list(
                range(1, len(head['frames']) + 1)
            )
            assert head['context']['standard_vsync'] is True
            if state['flags']['gpu_finish']:
                assert g['frame_profile']['gpu_finish']['samples'] > 0
            measured.append(g)
        active = [
            r
            for r in state['scroll_graphics']
            if r['scroll'] == ('selector:Ark' if area == 'ark' else area)
        ]
        assert active and all(r['original_stencil_preserved'] for r in active), active
        if index in (0, 1):
            shot(
                combo.replace('+', '_')
                + '_'
                + area
                + ('_after' if index == 0 else '_back')
            )
    shot(combo.replace('+', '_') + '_' + area)
    gestures.extend(measured)
    records.append(
        {'area': area, 'combination': combo, 'gestures': len(measured), 'state': state}
    )
    return s


def idle_measurement():
    menu()
    action('5 Sekunden Ruhe messen')
    time.sleep(7)
    s = idle()
    result = s['variant_idle_measurement']
    assert result['status'] == 'MEASURED_NO_FORCED_REDRAW', result
    assert result['gpu_finish_calls'] == 0, result
    assert result['effective_maxfps'] > 0, result
    assert result['flips'] == 0, result
    idle_rows.append(result)


def native_comma_attempt():
    import xml.etree.ElementTree as ET

    result = {'status': 'UNVERIFIED', 'literal_comma_received': False}
    key = 'current:ScaleDirect'
    rect, st = ui.reach(lambda s: s['inputs'][key]['rect'], lambda s: s['page_scroll'])
    ui.tap(rect, st)
    st = wait_editor(key)
    ui.adb('shell', 'input', 'keyevent', '123')
    for _ in st['inputs'][key]['text']:
        ui.adb('shell', 'input', 'keyevent', '67')
    ui.adb('shell', 'input', 'text', '1')
    time.sleep(1)
    shot('gboard_decimal_before_comma')
    try:
        subprocess.run(
            ['adb', 'shell', 'uiautomator', 'dump', '/sdcard/nte_a8_ime.xml'],
            check=True,
            capture_output=True,
            timeout=20,
        )
        raw = ui.adb('shell', 'cat', '/sdcard/nte_a8_ime.xml')
        (ui.out / 'gboard_keyboard.xml').write_text(raw, encoding='utf-8', newline='\n')
        root = ET.fromstring(raw)
        candidates = [
            n
            for n in root.iter('node')
            if n.get('package') == 'com.google.android.inputmethod.latin'
            and (
                n.get('text') == ','
                or (
                    n.get('content-desc', '').lower().startswith(('komma', 'comma'))
                    or n.get('content-desc') == ','
                )
            )
        ]
        if len(candidates) == 1:
            import re

            x1, y1, x2, y2 = map(
                int, re.findall(r'\d+', candidates[0].get('bounds', ''))
            )
            ui.adb('shell', 'input', 'tap', str((x1 + x2) // 2), str((y1 + y2) // 2))
            ui.adb('shell', 'input', 'text', '5')
            st = idle()
            actual = st['inputs'][key]['text']
            assert actual in ('1,5', '1.5'), (
                'Lost/misinterpreted native decimal',
                actual,
            )
            result.update(
                status='PASS' if actual == '1,5' else 'UNVERIFIED_KEY_EMITS_POINT',
                literal_comma_received=actual == '1,5',
                actual=actual,
            )
        else:
            result.update(
                status='UNVERIFIED_NO_UNIQUE_COMMA_KEY',
                visible_keys=[
                    n.get('content-desc') or n.get('text')
                    for n in root.iter('node')
                    if n.get('package') == 'com.google.android.inputmethod.latin'
                ],
            )
    except (
        subprocess.TimeoutExpired,
        subprocess.CalledProcessError,
        ET.ParseError,
    ) as error:
        ui.app_logs()  # A dead app is a failure, never an unsuccessful hint trial.
        result.update(status='UNVERIFIED_IME_INSPECTION', reason=type(error).__name__)
    shot('gboard_decimal_after_attempt')
    if ui.read_ime_state(ui.adb('shell', 'dumpsys', 'input_method'))['shown']:
        ui.adb('shell', 'input', 'keyevent', '4')
    return result


# The old driver used generic snapshots while performance observations can be
# deferred. Request a bounded NEW nonce and idle state for every UI traversal.
# This is read-only and brings the already running Activity to the foreground.
ui.fresh = idle

try:
    from a7_prepare_locale import prepare_locale

    locale_setup = prepare_locale()
    ui.adb('shell', 'am', 'force-stop', PKG)
    from c1_fixture_state import preserve_fixture_state

    preserve_fixture_state(ui, 'a7_variants_android')
    ui.adb('logcat', '-c')
    ui.adb(
        'shell',
        'am',
        'start',
        '-n',
        ACTIVITY,
        '--ez',
        'nte_ci_test',
        'true',
        '--ez',
        'nte_a3_cause',
        'true',
        '--ez',
        'nte_ci_frame_profiling',
        'true',
    )
    for _ in range(40):
        time.sleep(1)
        try:
            s = ui.state()
            break
        except AssertionError:
            continue
    else:
        raise AssertionError('App did not start')
    assert s['render_variants']['combination'] == 'STANDARD_VSYNC_CULL'
    assert s['render_variants']['standard_vsync'] is True
    assert tuple(s['render_variants']['flags']) == ('gpu_finish',)
    for title, value in [
        ('Leistungstyp', 'DAMAGE'),
        ('Skalierung', 'ANG'),
        ('Krit möglich?', 'TRUE'),
        ('Bruch relevant?', 'TRUE'),
        ('Zyklusreaktion', 'BLOSSOM'),
    ]:
        ui.choose(title, value)
    assert tuple(VARIANT_LABELS) == ('gpu_finish',)
    s = set_flags(())
    combo = s['render_variants']['combination']
    for step in range(4):
        page(step)
        measure('step' + str(step + 1), combo)
    page(0)
    rect, s = ui.reach(
        lambda s: s['selectors']['Ark']['rect'], lambda s: s['page_scroll']
    )
    ui.tap(rect, s)
    s = idle()
    assert_complete_ark_choices(s['modal']['rows'])
    s = measure('ark', combo)
    ui.tap(s['modal']['cancel'], s)
    idle_measurement()
    page(1)
    set_flags(('gpu_finish',))
    measure('step2', 'STANDARD_VSYNC_CULL+gpu_finish', 3)
    set_flags(())
    idle_measurement()
    s = idle()
    state = s['render_variants']
    assert state['flags'] == {'gpu_finish': False} and state['standard_vsync']
    assert not state['errors'] and state['clock']['effective_maxfps'] > 0
    assert all(r['original_stencil_preserved'] for r in state['scroll_graphics'])
    groups = s['variant_groups']
    assert any(g['timing_perturbed'] for g in groups)
    start_profiles = s['gesture_start_profiles']
    assert start_profiles['first'] and start_profiles['recent']
    # Field-specific hint is checked against the actual persisted journal below.
    rect, s = ui.reach(
        lambda s: s['inputs']['current:CycleIntensity']['rect'],
        lambda s: s['page_scroll'],
    )
    ui.tap(rect, s)
    s = wait_editor('current:CycleIntensity')
    assert s['inputs']['current:CycleIntensity']['text'] == ''
    ui.adb('shell', 'input', 'text', '-15')
    s = idle()
    assert s['inputs']['current:CycleIntensity']['text'] == '-15'
    assert s['inputs']['current:CycleIntensity']['hint'] == 'Vorzeichen ungeprüft'
    if ui.read_ime_state(ui.adb('shell', 'dumpsys', 'input_method'))['shown']:
        ui.adb('shell', 'input', 'keyevent', '4')
    comma_result = native_comma_attempt()
    menu()
    s = idle()
    layouts = s['debug']['button_text_layout']
    assert layouts
    for text, info in layouts.items():
        assert info['shorten'] is False
        assert info['texture'][1] <= info['size'][1] - 10
        assert info['text_size'][0] <= info['size'][0] - 10
    shot('debug_labels_original_rounding')
    # Isolated storage/UI fixture only, after all real gesture measurements.
    # Does not inject game/model/input state or count as a performance sample.
    ui.adb(
        'shell',
        'am',
        'start',
        '--activity-single-top',
        '-n',
        ACTIVITY,
        '--ei',
        'nte_ci_fill_summary',
        '257',
    )
    s = idle()
    assert (
        s['report_buffer_warning']
        == 'Speicher voll – bitte jetzt exportieren, ältere Messungen werden überschrieben'
    )
    assert s['debug']['warning_rect'] is not None
    assert ui.visible(s['debug']['warning_rect'], s['debug']['bounds'], s)
    shot('visible_summary_full_warning')
except Exception:
    failure = traceback.format_exc()
    native_window_evidence('failure_window')
finally:
    ui.collect_private_debug()
    journal_proof = []
    for path in (ui.out / 'private_debug').glob('events_*.jsonl'):
        for line in path.read_text(encoding='utf-8').splitlines():
            row = json.loads(line)
            if (
                row.get('event') == 'input'
                and row.get('field') == 'current:CycleIntensity'
                and row.get('raw') == '-15'
            ):
                journal_proof.append(row)
    if not failure:
        if not journal_proof or any(
            r.get('hint') != 'Vorzeichen ungeprüft' for r in journal_proof
        ):
            failure = 'Persisted input journal/visible sign hint mismatch: ' + repr(
                journal_proof
            )
    (ui.out / 'app_logcat.txt').write_text(
        ui.app_logs(), encoding='utf-8', newline='\n'
    )
    result = {
        'status': 'FAIL' if failure else 'PASS',
        'failure': failure,
        'records': records,
        'direction_proofs': direction_proofs,
        'gestures': gestures,
        'idle': idle_rows,
        'final_state': locals().get('state'),
        'groups': locals().get('groups'),
        'first10_start_profiles': locals().get('start_profiles'),
        'native_comma_attempt': locals().get('comma_result'),
        'locale_setup': locals().get('locale_setup'),
        'persisted_sign_hint_proof': locals().get('journal_proof'),
        'summary_fixture_scope': 'CI-only storage warning, not a game/model/performance input',
        'source_commit': os.environ['GITHUB_SHA'],
        'runtime_source': runtime_source,
        'scope': 'Actual AVD taps/gestures and GL proxies. Not physical Samsung performance, not a graphics screenshot judgment.',
    }
    with (ui.out / 'result.json').open('x', encoding='utf-8', newline='\n') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
assert result['status'] == 'PASS', result
