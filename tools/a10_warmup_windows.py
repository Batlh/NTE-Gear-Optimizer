"""Fresh GL processes OFF/ON, complete first native Windows result scroll."""

import json
import os
from pathlib import Path
import subprocess
import sys

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
root = Path(__file__).resolve().parents[1]
metadata = root / 'BUILD_METADATA.json'
expected = {'test_build': True, 'commit': os.environ['GITHUB_SHA']}
if metadata.exists():
    actual = json.loads(metadata.read_text(encoding='utf-8'))
    assert all(actual.get(k) == v for k, v in expected.items())
else:
    with metadata.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(expected, stream)
if len(sys.argv) == 1:
    for mode in ('off', 'on'):
        subprocess.run([sys.executable, __file__, mode], check=True)
    raise SystemExit(0)
assert sys.argv[1:] in (['off'], ['on'])
mode = sys.argv[1]
observation = mode == 'on'
source = root / 'tools/a5_profile_windows.py'
prefix = source.read_text(encoding='utf-8').split('\napp = PerformanceProbe()')[0]
prefix = prefix.replace('build/a5_profile_windows', 'build/a10_warmup_windows/' + mode)
namespace = {'__file__': str(source), '__name__': '_a10_warmup_windows_helpers'}
exec(compile(prefix, str(source), 'exec'), namespace)
Base, Clock, out = (namespace[k] for k in ['PerformanceProbe', 'Clock', 'OUT'])


class WarmupProbe(Base):
    def on_start(self):
        self.failure = self.drag_error = None
        self.records = []
        self.endpoint_records = []
        self.warmup = None
        self.actions = self.scenario()
        self.debug.frame_profiler.enabled = True
        Clock.schedule_once(self.advance, 1)

    def scenario(self):
        assert not self.debug.variants.draw_probe_enabled
        self.vm.choose_character('ADLER')
        self.vm.set_override('ProfileType', 'DAMAGE')
        self.vm.set_override('ScalingStat', 'ANG')
        self.vm.current['ScaleDirect'] = '1.52'
        self.vm.calculate()
        if observation:
            assert self.debug.variants.request_draw_probe(True) == 'APPLIED'
        self.vm.step = 3
        self.render()
        for _ in range(100):
            last = self.result_warmup.snapshot()['last']
            assert not last['status'].startswith('UNVERIFIED'), last
            if last['status'] == 'PREPARED':
                break
            yield 0.05
        else:
            raise AssertionError('No native Windows texture preparation')
        assert last['outside_gesture'] and last['textures'] > 0
        self.warmup = self.result_warmup.snapshot()
        self.capture_view(out, 'first_entry')
        original = self.debug.state()['result']
        for up, target in ((True, 0.0), (False, 1.0)):
            count = 0
            while abs(self.scroll.scroll_y - target) > 0.00001:
                assert count < 30, 'First native scroll did not reach actual edge'
                prior = {
                    g['touch_id'] for g in self.debug.scroll_observer.metrics.recent
                }
                before = self.scroll.scroll_y
                self.drag(up)
                yield 1.8
                for _ in range(150):
                    if (
                        self.debug.scroll_observer.metrics.current is None
                        and not self.active_touches
                    ):
                        break
                    yield 0.1
                else:
                    raise AssertionError('Native gesture did not settle')
                after = self.scroll.scroll_y
                assert after < before if up else after > before
                rows = [
                    g
                    for g in self.debug.scroll_observer.metrics.recent
                    if g['touch_id'] not in prior and g['scroll'] == 'step4'
                ]
                assert len(rows) == 1, rows
                gesture = rows[0]
                if gesture['status'] != 'MEASURED_GL_FLIP_PROXY':
                    # A final few content pixels can reach the actual edge
                    # without enough moving frames for cadence statistics.
                    # Keep this endpoint proof UNVERIFIED, never a timing PASS.
                    remaining_px = abs(before - target) * max(
                        0, self.body.height - self.scroll.height
                    )
                    assert gesture['status'] == 'UNVERIFIED_INSUFFICIENT_FRAMES', (
                        gesture
                    )
                    assert abs(after - target) <= 0.00001 and remaining_px <= 10, (
                        before,
                        after,
                        remaining_px,
                        gesture,
                    )
                    self.endpoint_records.append(
                        {
                            'observation': observation,
                            'before': before,
                            'after': after,
                            'remaining_px': remaining_px,
                            'gesture': gesture,
                            'timing_status': 'UNVERIFIED_INSUFFICIENT_FRAMES',
                        }
                    )
                    count += 1
                    continue
                profile = gesture['frame_profile']
                assert profile['render_variants']['draw_probe_enabled'] is observation
                assert all(
                    row['original_stencil_preserved']
                    for row in profile['render_variants']['scroll_graphics']
                )
                assert self.debug.state()['result'] == original
                if observation:
                    assert profile['draw_observations']
                    first = [
                        change
                        for frame in profile['draw_observations']
                        for change in frame['observation'][
                            'gl_name_changes_during_draw'
                        ]
                        if change['before'] <= 0 < change['after']
                    ]
                    assert not first, ('First GL allocation remained in gesture', first)
                else:
                    assert not profile['draw_observations']
                    assert all(
                        value == 0
                        for value in profile['render_variants'][
                            'draw_probe_calls'
                        ].values()
                    )
                self.records.append(
                    {
                        'observation': observation,
                        'up': up,
                        'before': before,
                        'after': after,
                        'gesture': gesture,
                    }
                )
                count += 1
            assert count > 0, 'Result fixture did not actually scroll'
            self.capture_view(out, 'edge_' + str(target))

    def finish(self):
        result = {
            'status': 'FAIL' if self.failure else 'PASS',
            'failure': self.failure,
            'observation': observation,
            'warmup': self.warmup,
            'records': self.records,
            'endpoint_records': self.endpoint_records,
            'last_gestures': list(self.debug.scroll_observer.metrics.recent),
            'last_scroll_y': self.scroll.scroll_y,
            'source_commit': os.environ['GITHUB_SHA'],
            'scope': 'Isolated Windows CI real OS drags, fresh process OFF/ON, complete first down/up traversal. No physical Samsung timing assertion.',
        }
        (out / 'result.json').write_text(
            json.dumps(result, ensure_ascii=False, indent=2),
            encoding='utf-8',
            newline='\n',
        )
        self.stop()


app = WarmupProbe()
app.run()
assert not app.failure, app.failure
