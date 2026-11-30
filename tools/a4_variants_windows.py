"""CI-only native mouse checks for the same reversible renderer controls."""

import json
import os
from pathlib import Path
import subprocess
import sys
import traceback

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
root = Path(__file__).resolve().parents[1]
metadata = root / 'BUILD_METADATA.json'
assert not metadata.exists()
with metadata.open('x', encoding='utf-8', newline='\n') as f:
    json.dump(
        {
            'test_build': True,
            'commit': os.environ['GITHUB_SHA'],
            'emulator_test_only': False,
        },
        f,
    )
    f.write('\n')
source = root / 'tools/a5_profile_windows.py'
prefix = source.read_text(encoding='utf-8').split('\napp = PerformanceProbe()')[0]
namespace = {'__file__': str(source), '__name__': '_a7_native_windows_driver'}
exec(compile(prefix, str(source), 'exec'), namespace)
Base, Clock, Window = (namespace[k] for k in ['PerformanceProbe', 'Clock', 'Window'])
from nte_gear_optimizer_app.render_variants import VARIANT_LABELS

# Mechanically reuse the proven OS mouse drag on a chosen actual viewport.
# No touch dispatch, scroll_y assignment or app.scroll replacement.
start = prefix.index('    def drag(self, up):')
end = prefix.index('\n    def tap(self, widget):', start)
drag_source = (
    prefix[start:end]
    .replace('def drag(self, up):', 'def drag_view(self, scroll, up):')
    .replace('self.scroll', 'scroll')
)
scope = {}
exec(compile('class ViewDrag:\n' + drag_source, str(source), 'exec'), namespace, scope)

out = Path('build/a7_variants_windows')
out.mkdir(parents=True, exist_ok=False)


class VariantsProbe(Base):
    drag_view = scope['ViewDrag'].drag_view

    def on_start(self):
        self.failure = self.drag_error = None
        self.records = []
        self.actions = self.scenario()
        self.debug.frame_profiler.enabled = True
        Clock.schedule_once(self.advance, 1)

    def visible(self, widget, scroll):
        x, y = widget.to_window(widget.x, widget.y)
        sx, sy = scroll.to_window(scroll.x, scroll.y)
        return (
            x >= sx - 1
            and x + widget.width <= sx + scroll.width + 1
            and y >= sy - 1
            and y + widget.height <= sy + scroll.height + 1
        )

    def press(self, prefix):
        for _ in range(24):
            popup, buttons = self.active_debug
            names = [name for name in buttons if name.startswith(prefix)]
            assert len(names) == 1, (prefix, names)
            button, scroll = buttons[names[0]], self.active_debug_scroll
            if self.visible(button, scroll):
                self.tap(button)
                yield 0.9
                return
            bx, by = button.to_window(button.x, button.y)
            sx, sy = scroll.to_window(scroll.x, scroll.y)
            self.drag_view(scroll, by + button.height > sy + scroll.height)
            yield 1.5
        raise AssertionError('Menu option not reachable: ' + prefix)

    def menu(self):
        self.tap(self.debug_button)
        yield 0.9
        yield from self.press('Bildtakt und Grafik')

    def scenario(self):
        original = self.debug.state()
        assert self.debug.variants.snapshot()['combination'] == 'BASELINE'
        combinations = [
            (),
            *((name,) for name in VARIANT_LABELS),
            tuple(VARIANT_LABELS),
            (),
        ]
        for wanted in combinations:
            yield from self.menu()
            for name in VARIANT_LABELS:
                if self.debug.variants.settings.flags[name] != (name in wanted):
                    yield from self.press(VARIANT_LABELS[name])
                    assert self.debug.variants.settings.flags[name] == (name in wanted)
            yield from self.press('Zurück')
            yield from self.press('Schließen')
            before = len(self.debug.scroll_observer.metrics.recent)
            for up in [False, True, False, True, False]:
                self.drag_view(self.scroll, up)
                yield 1.8
            # Finish actual inertia before checking/capturing. Never render an
            # export into the timing window of a still active gesture.
            for _ in range(250):
                if (
                    self.debug.scroll_observer.metrics.current is None
                    and not self.active_touches
                ):
                    break
                yield 0.1
            else:
                raise AssertionError('No actual idle after native drag')
            current = self.debug.state()
            for key in [
                'character_id',
                'ark_id',
                'profile_id',
                'branch_id',
                'overrides',
                'inputs',
                'result',
            ]:
                assert current[key] == original[key], key
            state = self.debug.variants.snapshot()
            assert not state['errors'], state
            measured = list(self.debug.scroll_observer.metrics.recent)[before:]
            assert measured, 'No measured native gesture'
            inventories = [g['frame_profile']['inventory'] for g in measured]
            assert all(i.get('page') == 1 for i in inventories), inventories
            if not wanted and not self.records:
                self.baseline_border_images = inventories[0]['instruction_types'].get(
                    'BorderImage', 0
                )
            if 'scissor' in wanted:
                assert all(
                    i['instruction_types'].get('ScissorPush', 0) > 0
                    for i in inventories
                ), inventories
            if 'flat_surfaces' in wanted:
                assert all(
                    i['instruction_types'].get('BorderImage', 0)
                    < self.baseline_border_images
                    for i in inventories
                ), inventories
            self.records.append(
                {
                    'requested': list(wanted),
                    'state': state,
                    'gestures': list(self.debug.scroll_observer.metrics.recent)[
                        before:
                    ],
                }
            )
            # ANGLE's post-swap GL readback is black. Use the same native
            # CI-window capture as the existing packaged smoke, not a renderer.
            name = 'variant_' + str(len(self.records))
            self.capture_view(out, name)
            from PIL import Image, ImageStat

            with Image.open(out / (name + '.png')) as image:
                client = image.convert('RGB').crop(
                    (20, 80, image.width - 20, image.height - 60)
                )
                assert max(ImageStat.Stat(client).stddev) > 10, (
                    'Blank native screenshot'
                )
                assert len(client.getcolors(1000000) or []) > 50, (
                    'No rendered native controls'
                )
        assert self.debug.variants.snapshot()['combination'] == 'BASELINE'
        assert all(
            not x['scissor']
            and x['original_stencil_restored']
            and x['hidden_child_canvases'] == 0
            for x in self.debug.variants.snapshot()['scroll_graphics']
        )
        yield from self.menu()
        yield from self.press('5 Sekunden Ruhe messen')
        yield 7.5
        result = self.debug.variants.idle_measurement
        assert (
            result['status'] == 'MEASURED_NO_FORCED_REDRAW'
            and result['gpu_finish_calls'] == 0
        ), result
        assert result['effective_maxfps'] > 0 and result['flips_per_second'] < 10, (
            result
        )
        self.idle_result = result

    def finish(self):
        with (out / 'result.json').open('x', encoding='utf-8', newline='\n') as f:
            json.dump(
                {
                    'status': 'FAIL' if self.failure else 'PASS',
                    'failure': self.failure,
                    'source_commit': os.environ['GITHUB_SHA'],
                    'records': self.records,
                    'idle': getattr(self, 'idle_result', None),
                    'scope': 'Actual isolated Windows OS mouse with real Kivy canvas; no Samsung performance claim.',
                },
                f,
                ensure_ascii=False,
                indent=2,
            )
        self.stop()


app = VariantsProbe()
app.run()
assert not app.failure, app.failure
