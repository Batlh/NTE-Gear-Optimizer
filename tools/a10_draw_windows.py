"""CI-only real OS drags on the actual result page, paired ABBA diagnostics."""

import json
import os
from pathlib import Path
import sys

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
root = Path(__file__).resolve().parents[1]
metadata = root / 'BUILD_METADATA.json'
assert not metadata.exists()
metadata.write_text(
    json.dumps({'test_build': True, 'commit': os.environ['GITHUB_SHA']}),
    encoding='utf-8',
    newline='\n',
)
source = root / 'tools/a5_profile_windows.py'
prefix = source.read_text(encoding='utf-8').split('\napp = PerformanceProbe()')[0]
namespace = {'__file__': str(source), '__name__': '_a10_native_windows_driver'}
exec(compile(prefix, str(source), 'exec'), namespace)
Base, Clock = (namespace[k] for k in ['PerformanceProbe', 'Clock'])
out = Path('build/a10_draw_windows')
out.mkdir(parents=True, exist_ok=False)


class DrawProbe(Base):
    def on_start(self):
        self.failure = self.drag_error = None
        self.records = []
        self.actions = self.scenario()
        self.debug.frame_profiler.enabled = True
        assert self.debug.variants.request_draw_probe(True) == 'APPLIED'
        Clock.schedule_once(self.advance, 1)

    def scenario(self):
        # Fixed identical render fixture, outside measured input. Not a core test.
        self.vm.choose_character('ADLER')
        self.vm.set_override('ProfileType', 'DAMAGE')
        self.vm.set_override('ScalingStat', 'ANG')
        self.vm.current['ScaleDirect'] = '1.52'
        self.vm.calculate()
        for block, cull in enumerate((True, False, False, True)):
            self.vm.step = 2
            self.render()
            yield 0.3
            assert self.debug.variants.set_result_cull(cull)
            self.vm.step = 3
            self.render()
            yield 0.4
            assert self.result_warmup.snapshot()['last']['status'] == 'PREPARED', (
                self.result_warmup.snapshot()
            )
            original = self.debug.state()['result']
            for index in range(5):
                before = {
                    g['touch_id'] for g in self.debug.scroll_observer.metrics.recent
                }
                position = self.scroll.scroll_y
                self.drag(position >= 0.5)
                yield 1.8
                for _ in range(100):
                    if (
                        self.debug.scroll_observer.metrics.current is None
                        and not self.active_touches
                    ):
                        break
                    yield 0.1
                else:
                    raise AssertionError('Gesture did not settle')
                new = [
                    g
                    for g in self.debug.scroll_observer.metrics.recent
                    if g['touch_id'] not in before
                    and g['scroll'] == 'step4'
                    and g['status'] == 'MEASURED_GL_FLIP_PROXY'
                ]
                assert len(new) == 1, new
                g = new[0]
                assert abs(self.scroll.scroll_y - position) > 0.000001
                assert g['frame_profile']['page_entry']['first_after_entry'] is (
                    index == 0
                )
                assert g['frame_profile']['draw_observations']
                assert self.debug.state()['result'] == original
                assert not self.debug.variants.snapshot()['errors']
                self.records.append(
                    {'block': block, 'cull': cull, 'index': index, 'gesture': g}
                )
            self.capture_view(out, 'block_' + str(block))

    def finish(self):
        result = {
            'status': 'FAIL' if self.failure else 'PASS',
            'failure': self.failure,
            'records': self.records,
            'source_commit': os.environ['GITHUB_SHA'],
            'scope': 'Actual OS mouse and Kivy canvas in isolated Windows runner. Fixed render fixture, not a game calculation test.',
        }
        (out / 'result.json').write_text(
            json.dumps(result, ensure_ascii=False, indent=2),
            encoding='utf-8',
            newline='\n',
        )
        self.stop()


app = DrawProbe()
app.run()
assert not app.failure, app.failure
