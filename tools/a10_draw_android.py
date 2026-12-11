"""Isolated AVD real taps/drags: step4 first-after-entry vs follow-ups, ABBA."""

from pathlib import Path
import json
import os
import subprocess
import time
import traceback

assert os.environ.get('GITHUB_ACTIONS') == 'true'
source = Path(__file__).with_name('a7_variants_android.py')
prefix = source.read_text(encoding='utf-8').split('\ntry:\n    from a7_prepare_locale')[
    0
]
prefix = prefix.replace('build/a7_variants_android', 'build/a10_draw_android')
namespace = {'__file__': str(source), '__name__': '_a10_shared_android_helpers'}
exec(compile(prefix, str(source), 'exec'), namespace)
ui, PKG, ACTIVITY, page, menu, idle, action, shot = (
    namespace[k]
    for k in ['ui', 'PKG', 'ACTIVITY', 'page', 'menu', 'idle', 'action', 'shot']
)
records = []
failure = None
try:
    from a7_prepare_locale import prepare_locale

    locale_setup = prepare_locale()
    ui.adb('shell', 'am', 'force-stop', PKG)
    from c1_fixture_state import preserve_fixture_state

    preserve_fixture_state(ui, 'a10_draw_android')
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
            s = ui.state()
            break
        except AssertionError:
            continue
    else:
        raise AssertionError('App did not start within90seconds')
    ui.choose('Charakter', 'ADLER')
    ui.choose('Leistungstyp', 'DAMAGE')
    ui.choose('Skalierung', 'ANG')
    page(1)
    # Same non-complete manual state as the actual Samsung spike report.
    ui.field('current:ScaleDirect', '1.52', 'current_scale')
    ui.adb('shell', 'input', 'keyevent', '4')
    page(2)
    menu()
    action('Karten-/Texturbeobachtung')
    action('Zurück')
    s = action('Schließen')
    assert s['render_variants']['draw_probe_enabled']
    for block, cull in enumerate((True, False, False, True)):
        menu()
        s = idle()
        current = s['render_variants']['result_cull_override'] is not False
        if current != cull:
            s = action('Schritt 4: Ausblenden')
        action('Zurück')
        action('Schließen')
        page(2)
        s = page(3)
        assert s['result_texture_warmup']['last']['status'] == 'PREPARED', s[
            'result_texture_warmup'
        ]
        original_inputs, original_result = s['comparison_inputs'], s['result']
        shot('block_' + str(block) + '_before')
        for index in range(5):
            old = {g['touch_id'] for g in s['performance_probe']['gestures']}
            before = s['scroll_y']
            reverse = before < 0.5
            ui.swipe(s['page_scroll'], s, reverse=reverse)
            s = idle()
            delta = s['scroll_y'] - before
            assert delta > 0.000001 if reverse else delta < -0.000001
            new = [
                g
                for g in s['performance_probe']['gestures']
                if g['touch_id'] not in old
                and g['scroll'] == 'step4'
                and g['status'] == 'MEASURED_GL_FLIP_PROXY'
            ]
            assert len(new) == 1, new
            g = new[0]
            profile = g['frame_profile']
            assert profile['page_entry']['first_after_entry'] is (index == 0)
            assert profile['page_entry']['gesture_since_entry'] == index + 1
            assert profile['draw_observations'], profile
            state = profile['render_variants']
            assert (state['result_cull_override'] is not False) is cull
            assert all(
                x['original_stencil_preserved'] for x in state['scroll_graphics']
            )
            assert not state['errors'] and not state['flags']['gpu_finish']
            assert (
                s['comparison_inputs'] == original_inputs
                and s['result'] == original_result
            )
            records.append(
                {
                    'block': block,
                    'cull': cull,
                    'index': index,
                    'before_scroll_y': before,
                    'after_scroll_y': s['scroll_y'],
                    'gesture': g,
                }
            )
        shot('block_' + str(block) + '_after')
        page(2)
    # Build exactly the short report users export, outside all timing windows.
    from nte_gear_optimizer_app.short_report import render_short_report

    payload = {
        'device': {},
        'performance_summary': {'slowest_10': []},
        'events': [],
        'state': {
            'render_variants': s['render_variants'],
            'result_texture_warmup': s['result_texture_warmup'],
            'scroll_summary': {'gestures': [r['gesture'] for r in records]},
        },
    }
    (ui.out / 'short_report.txt').write_text(
        render_short_report(payload), encoding='utf-8', newline='\n'
    )
except Exception:
    failure = traceback.format_exc()
finally:
    # Retain the primary exception even when the process has died.
    logs = subprocess.run(
        ['adb', 'logcat', '-d'],
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace',
    )
    (ui.out / 'unfiltered_logcat.txt').write_text(
        logs.stdout + logs.stderr, encoding='utf-8', newline='\n'
    )
    result = {
        'status': 'FAIL' if failure else 'PASS',
        'failure': failure,
        'records': records,
        'runtime_source': os.environ['GITHUB_SHA'],
        'locale_setup': locals().get('locale_setup'),
        'scope': 'ABBA on same isolated AVD, actual taps and drags. No physical Samsung timing claim. GPU upload duration remains UNVERIFIED.',
    }
    (ui.out / 'result.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n',
        encoding='utf-8',
        newline='\n',
    )
assert result['status'] == 'PASS', result['failure']
