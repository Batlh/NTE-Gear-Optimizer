"""Actual menu taps and gestures; read-only native graphics/idle observations."""

import os

os.environ['NTE_A3_OUTPUT_DIR'] = 'build/a7_variants_android'
import json
import subprocess
import time
import traceback
import uuid
from pathlib import Path
import a3_android_common as ui
from nte_gear_optimizer_app.render_variants import VARIANT_LABELS, combination_key

PKG = 'io.github.batlh.nte_gear_optimizer'
ACTIVITY = PKG + '/org.kivy.android.PythonActivity'
records, gestures, idle_rows = [], [], []
baseline_border_images = {}
failure = None
raw_fresh = ui.fresh
observed_initial_window = False
probe = json.loads(Path('build/a3_probe_apk.json').read_text(encoding='utf-8'))
runtime_source = probe['metadata']['commit']
assert runtime_source == '5b870c475961bdeee437533aed11fd521bbfeaba'
assert probe['metadata']['emulator_test_only'] is True
assert 'Success' in ui.adb('install', '-r', probe['apk'])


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
    return action('Bildtakt und Grafik')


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
    for index in range(count):
        old_ids = {g['touch_id'] for g in s['performance_probe']['gestures']}
        view = s['modal']['scroll'] if area == 'ark' else s['page_scroll']
        ui.swipe(view, s, reverse=index % 2 == 1)
        s = idle()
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
            assert g['variant_combination'] == combo, g
            inventory = g['frame_profile']['inventory']
            expected_page = {'step2': 2, 'step4': 4, 'ark': 'selector:Ark'}[area]
            assert inventory.get('page') == expected_page, (area, combo, inventory)
            types = inventory['instruction_types']
            if combo == 'BASELINE':
                baseline_border_images.setdefault(area, types.get('BorderImage', 0))
            if state['flags']['scissor']:
                assert types.get('ScissorPush', 0) > 0, (area, combo, inventory)
            if state['flags']['flat_surfaces']:
                assert types.get('BorderImage', 0) < baseline_border_images[area], (
                    area,
                    combo,
                    inventory,
                )
            measured.append(g)
        if state['flags']['scissor']:
            active = (
                [
                    r
                    for r in state['scroll_graphics']
                    if r['scroll'].startswith('selector:')
                ]
                if area == 'ark'
                else [r for r in state['scroll_graphics'] if r['scroll'] == area]
            )
            assert active and all(
                r['scissor']
                and r['clip_rect']
                and r['clip_rect'][2] > 0
                and r['clip_rect'][3] > 0
                for r in active
            ), active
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
    assert result['flips_per_second'] < 10, result
    idle_rows.append(result)


# The old driver used generic snapshots while performance observations can be
# deferred. Request a bounded NEW nonce and idle state for every UI traversal.
# This is read-only and brings the already running Activity to the foreground.
ui.fresh = idle

try:
    ui.adb('shell', 'am', 'force-stop', PKG)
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
    assert s['render_variants']['combination'] == 'BASELINE'
    for title, value in [
        ('Leistungstyp', 'DAMAGE'),
        ('Skalierung', 'ANG'),
        ('Krit möglich?', 'TRUE'),
        ('Bruch relevant?', 'TRUE'),
        ('Zyklusreaktion', 'BLOSSOM'),
    ]:
        ui.choose(title, value)
    configurations = [
        (),
        *((name,) for name in VARIANT_LABELS),
        tuple(VARIANT_LABELS),
        (
            'vsync_only',
            'opaque_background',
            'scissor',
            'flat_surfaces',
            'cull_offscreen',
        ),
    ]
    for wanted in configurations:
        page(1)
        s = set_flags(wanted)
        combo = s['render_variants']['combination']
        measure('step2', combo)
        page(3)
        measure('step4', combo)
        page(0)
        rect, s = ui.reach(
            lambda s: s['selectors']['Ark']['rect'], lambda s: s['page_scroll']
        )
        ui.tap(rect, s)
        s = idle()
        assert len(s['modal']['rows']) == 52
        s = measure('ark', combo)
        variants = s['render_variants']
        assert variants['hidden_root'] == (
            'opaque_background' in wanted and 'cull_offscreen' in wanted
        ), variants
        ui.tap(s['modal']['cancel'], s)
        idle_measurement()
    set_flags(())
    s = idle()
    state = s['render_variants']
    assert (
        not state['hidden_root']
        and state['flat_surfaces'] == 0
        and state['gpu_status'] == 'OFF'
    )
    assert all(
        not x['scissor']
        and x['original_stencil_restored']
        and x['hidden_child_canvases'] == 0
        for x in state['scroll_graphics']
    ), state
    assert not state['errors'] and state['clock']['effective_maxfps'] > 0, state
    groups = s['variant_groups']
    assert groups and any(r['timing_perturbed'] for r in groups), groups
except Exception:
    failure = traceback.format_exc()
    native_window_evidence('failure_window')
finally:
    ui.collect_private_debug()
    (ui.out / 'app_logcat.txt').write_text(
        ui.app_logs(), encoding='utf-8', newline='\n'
    )
    result = {
        'status': 'FAIL' if failure else 'PASS',
        'failure': failure,
        'records': records,
        'gestures': gestures,
        'idle': idle_rows,
        'final_state': locals().get('state'),
        'groups': locals().get('groups'),
        'source_commit': runtime_source,
        'driver_commit': os.environ['GITHUB_SHA'],
        'apk_sha256': __import__('hashlib')
        .sha256(Path(probe['apk']).read_bytes())
        .hexdigest()
        .upper(),
        'scope': 'Actual AVD taps/gestures and GL proxies. Not physical Samsung performance, not a graphics screenshot judgment.',
    }
    with (ui.out / 'result.json').open('x', encoding='utf-8', newline='\n') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
assert result['status'] == 'PASS', result
