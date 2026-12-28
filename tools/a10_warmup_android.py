"""Real first complete result-page scroll, observation OFF and ON, on CI AVD."""

import json
import os
from pathlib import Path
import subprocess
import time
import traceback
from scroll_edge_proof import extend_bound, native_pixel_edge

assert os.environ.get('GITHUB_ACTIONS') == 'true'
source = Path(__file__).with_name('a7_variants_android.py')
prefix = source.read_text(encoding='utf-8').split('\ntry:\n    from a7_prepare_locale')[
    0
]
prefix = prefix.replace('build/a7_variants_android', 'build/a10_warmup_android')
namespace = {'__file__': str(source), '__name__': '_a10_warmup_helpers'}
exec(compile(prefix, str(source), 'exec'), namespace)
ui, PKG, ACTIVITY, page, menu, idle, action, shot = (
    namespace[k]
    for k in ['ui', 'PKG', 'ACTIVITY', 'page', 'menu', 'idle', 'action', 'shot']
)
records, phases = [], []
failure = None


def wait_warmup():
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        state = idle()
        last = state['result_texture_warmup']['last']
        if last['status'] == 'PREPARED':
            assert last['outside_gesture'] and last['textures'] > 0
            return state
        assert not last['status'].startswith('UNVERIFIED'), last
    raise AssertionError('No completed native result texture preparation')


def measured_or_proven_edge(
    gesture, position, target, previous_measured, edge_proof=None
):
    if gesture['status'] == 'MEASURED_GL_FLIP_PROXY':
        return True
    assert gesture['status'] == 'UNVERIFIED_INSUFFICIENT_FRAMES', gesture['status']
    assert gesture['drawn_frames'] == 1, gesture['drawn_frames']
    assert gesture['end_reason'] == 'PHYSICS_STOPPED_POSITION_FLIPPED'
    assert position == target or (
        isinstance(edge_proof, dict)
        and edge_proof.get('status') == 'PROVEN_NATIVE_HALF_PIXEL_EDGE'
        and edge_proof.get('normalized_position') == position
        and edge_proof.get('normalized_target') == target
        and 0 <= edge_proof.get('remaining_upper_window_px', 1) < 0.5
    ), 'Unmeasurable interior gesture'
    assert previous_measured > 0, 'No complete measured scroll before edge'
    return False  # Retain UNVERIFIED; never invent edge FPS.


def traverse(state, observation, reverse):
    target = 1.0 if reverse else 0.0
    original = state['comparison_inputs'], state['result']
    count = 0
    measured = 0
    extent_upper = None
    native = any(
        p['scroll'] == 'step4'
        and p.get('android_over_scroller') is True
        and not p.get('native_failure')
        for p in state['performance_probe']['physics']
    )
    while (
        native_pixel_edge(state['scroll_y'], target, extent_upper, measured, native)
        is None
    ):
        assert count < 30, 'First complete scroll did not reach actual edge'
        before = state['scroll_y']
        prior = {g['touch_id'] for g in state['performance_probe']['gestures']}
        ui.swipe(state['page_scroll'], state, reverse=reverse)
        state = idle()
        assert state['scroll_y'] > before if reverse else state['scroll_y'] < before
        rows = [
            g
            for g in state['performance_probe']['gestures']
            if g['touch_id'] not in prior and g['scroll'] == 'step4'
        ]
        assert len(rows) == 1, rows
        gesture = rows[0]
        profile = gesture['frame_profile']
        intent = next(
            (
                t
                for t in state['performance_probe']['touch_intents']
                if t['touch_id'] == gesture['touch_id']
            ),
            None,
        )
        layout_calls = profile['statistics'].get('layout_calls', {}).get('sum', -1)
        if intent is not None:
            extent_upper = extend_bound(
                extent_upper,
                before,
                state['scroll_y'],
                gesture['distance_px'],
                intent['max_distance_px'],
                layout_calls=layout_calls,
            )
        edge_proof = native_pixel_edge(
            state['scroll_y'], target, extent_upper, measured, native
        )
        measured += int(
            measured_or_proven_edge(
                gesture, state['scroll_y'], target, measured, edge_proof
            )
        )
        assert profile['render_variants']['draw_probe_enabled'] is observation
        assert (state['comparison_inputs'], state['result']) == original
        assert all(
            g['original_stencil_preserved']
            for g in profile['render_variants']['scroll_graphics']
        )
        if observation:
            assert profile['draw_observations'], (
                'Diagnostic enabled but no real frame observations'
            )
            first = [
                change
                for frame in profile['draw_observations']
                for change in frame['observation']['gl_name_changes_during_draw']
                if change['before'] <= 0 < change['after']
            ]
            assert not first, ('First GL allocation remained in gesture', first)
        else:
            assert not profile['draw_observations']
            assert all(
                value == 0
                for value in profile['render_variants']['draw_probe_calls'].values()
            )
        records.append(
            {
                'observation': observation,
                'reverse': reverse,
                'before': before,
                'after': state['scroll_y'],
                'gesture': gesture,
                'native_pixel_edge_proof': edge_proof,
                'extent_upper_window_px': extent_upper,
            }
        )
        count += 1
    assert count > 0, 'Fixture did not exercise a scrollable result page'
    return state


try:
    from a7_prepare_locale import prepare_locale

    locale_setup = prepare_locale()
    for observation in (False, True):
        # A fresh Python/GL process in each condition; no warm retained page
        # from OFF is reused to make the diagnostic condition pass.
        ui.adb('shell', 'am', 'force-stop', PKG)
        from c1_fixture_state import preserve_fixture_state

        preserve_fixture_state(ui, 'a10_warmup_android')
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
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            time.sleep(1)
            try:
                state = ui.state()
                break
            except AssertionError:
                continue
        else:
            raise AssertionError('Fresh app did not start')
        assert not state['render_variants']['draw_probe_enabled']
        ui.choose('Charakter', 'ADLER')
        ui.choose('Leistungstyp', 'DAMAGE')
        ui.choose('Skalierung', 'ANG')
        page(1)
        rect, state = ui.reach(
            lambda s: s['inputs']['current:ScaleDirect']['rect'],
            lambda s: s['page_scroll'],
        )
        ui.tap(rect, state)
        namespace['wait_editor']('current:ScaleDirect')
        ui.adb('shell', 'input', 'text', '1.52')
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            state = idle()
            if state['inputs']['current:ScaleDirect']['text'] in ('1.52', '1,52'):
                break
        else:
            raise AssertionError('Fixture input1.52 not actually delivered')
        ui.adb('shell', 'input', 'keyevent', '4')
        page(2)
        if observation:
            menu()
            action('Karten-/Texturbeobachtung')
            action('Zurück')
            action('Schließen')
        page(3)
        state = wait_warmup()
        phases.append(
            {
                'observation': observation,
                'warmup': state['result_texture_warmup'],
                'initial': state['render_variants'],
            }
        )
        shot('first_entry_' + str(observation))
        state = traverse(state, observation, False)
        state = traverse(state, observation, True)
        shot('complete_return_' + str(observation))
    from nte_gear_optimizer_app.short_report import render_short_report

    payload = {
        'device': {},
        'performance_summary': {'slowest_10': []},
        'events': [],
        'state': {
            'render_variants': state['render_variants'],
            'result_texture_warmup': state['result_texture_warmup'],
            'scroll_summary': {'gestures': [r['gesture'] for r in records]},
        },
    }
    (ui.out / 'short_report.txt').write_text(
        render_short_report(payload), encoding='utf-8', newline='\n'
    )
except Exception:
    failure = traceback.format_exc()
finally:
    try:
        (ui.out / 'last_state.json').write_text(
            json.dumps(ui.state(), ensure_ascii=False, indent=2),
            encoding='utf-8',
            newline='\n',
        )
        ui.collect_private_debug()
    except Exception:
        pass
    log = subprocess.run(
        ['adb', 'logcat', '-d'],
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace',
    )
    (ui.out / 'unfiltered_logcat.txt').write_text(
        log.stdout + log.stderr, encoding='utf-8', newline='\n'
    )
    result = {
        'status': 'FAIL' if failure else 'PASS',
        'failure': failure,
        'phases': phases,
        'records': records,
        'source_commit': os.environ.get(
            'NTE_PROBE_PRODUCT_SHA', os.environ['GITHUB_SHA']
        ),
        'scope': 'Isolated AVD real input, fresh GL process for OFF/ON, complete first downward/upward scroll; no first observed GL names during gestures. CPU timings relative only, not a physical Samsung pass.',
    }
    (ui.out / 'result.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8', newline='\n'
    )
assert not failure, failure
