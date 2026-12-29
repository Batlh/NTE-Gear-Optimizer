"""Hosted CI only: paired same-runner inventory/adoption, real pointer gestures."""

from pathlib import Path
from copy import deepcopy
from types import SimpleNamespace
import os, sys, json, time

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
mode, tag = sys.argv[1:]
assert mode in ('inventory', 'inventory_profile', 'adoption')
r = Path.cwd()
driver = Path(__file__).resolve().parent
sys.path[:0] = [str(driver), str(r / 'tools'), str(r)]
sys.argv = [__file__, '411x860', '1']
source = driver / 'current_windows.py'
raw = source.read_text(encoding='utf-8').split('\napp = Probe()')[0]
raw = raw.replace("'build/d4_current_windows'", repr('build/d5_performance/' + tag))
# The immutable 2D-3 has no guide widget; the performance probe never uses it.
raw = raw.replace(
    'from nte_gear_optimizer_app.guide_table_model import table_model\n', ''
).replace('from nte_gear_optimizer_app.guide_table_widget import GuideTable\n', '')
ns = {'__name__': '_d5_performance', '__file__': str(source)}
exec(compile(raw, str(source), 'exec'), ns)
Base, out = ns['Base'], ns['out']
Clock, Window, native = ns['ns']['Clock'], ns['ns']['Window'], ns['ns']['native_button']
from d1_prepare_fixture import prepare
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.inventory_canonical import seal
from nte_gear_optimizer_app.comparison_storage import data_stamp
from kivy.uix.label import Label

# Use one identical current test-harness startup clock for both product versions.
# 2D-3's old helper fires Clock's stale scheduled timeout after heavy pre-run
# fixture preparation, only110ms after on_start (artifact01/02). This does not
# change the old app, trigger a draw or extend its real ten-second deadline.
import ast

harness_source = driver.parents[1] / 'tools/a3_desktop_fields.py'
harness_tree = ast.parse(harness_source.read_text(encoding='utf-8'))
harness_class = next(
    n
    for n in harness_tree.body
    if isinstance(n, ast.ClassDef) and n.name == 'FieldProbe'
)
harness_on_start = next(
    n
    for n in harness_class.body
    if isinstance(n, ast.FunctionDef) and n.name == 'on_start'
)
harness_scope = {
    '__name__': '_d5_ci_startup_harness',
    'Window': Window,
    'Clock': Clock,
    'time': time,
}
exec(
    compile(
        ast.Module(body=[harness_on_start], type_ignores=[]),
        str(harness_source),
        'exec',
    ),
    harness_scope,
)


def pointer(x, y, pressed=None):
    native(
        SimpleNamespace(center_x=x, center_y=y, to_window=lambda x, y: (x, y)), pressed
    )


class Probe(Base):
    on_start = harness_scope['on_start']

    @property
    def user_data_dir(self):
        return str(out / 'app_data')

    def build(self):
        prepare(Path(self.user_data_dir))
        store = InventoryStore(
            self.user_data_dir, self.vm.catalog, 'SYNTHETIC_CI_ONLY'
        ).load()
        assert len(store.records) == 2000
        if mode == 'adoption':
            older = json.loads(
                (r / 'data/patch_1_6_r1/base_catalog_2d2.json').read_bytes()
            )
            rows = deepcopy(store.records)
            for row in rows:
                row['data_stamp'] = data_stamp(older)
                row.update(seal(row))
            store.commit(records=rows)
        return super().build()

    def wait(self, predicate, message, seconds=60):
        deadline = time.monotonic() + seconds
        while not predicate():
            assert time.monotonic() < deadline, message
            yield 0.03

    def scenarios(self):
        yield 0.6
        ready = []
        self.inventory_menu.ensure(lambda: ready.append(True))
        yield from self.wait(lambda: bool(ready), 'inventory loaded')
        self.performance = {
            'mode': mode,
            'tag': tag,
            'source_head': __import__('subprocess')
            .check_output(['git', 'rev-parse', 'HEAD'], cwd=r, text=True)
            .strip(),
            'records': 2000,
            'runner': os.environ.get('RUNNER_NAME'),
            'list_open_ms': [],
            'scope': 'Same hosted Windows job; no Samsung inference. Pointer input is real OS input. No screenshots during measured gestures.',
        }
        if mode == 'adoption':
            assert self.inventory_menu.store.different_stamp_count() == 2000
            original = self.inventory_menu.store.adopt_all_data_stamps

            def work(*args, **kwargs):
                started = time.perf_counter()
                try:
                    result = original(*args, **kwargs)
                    self.performance['adopted_count'] = result
                    return result
                finally:
                    self.performance['adoption_work_ms'] = (
                        time.perf_counter() - started
                    ) * 1000

            self.inventory_menu.store.adopt_all_data_stamps = work
            self.inventory_menu.confirm_adopt_all()
            yield 0.4
            button = self.active_debug[1]['Übernahme bestätigen']
            pointer(button.center_x + 12, button.center_y)
            yield 0.1
            self.click(button)
            deadline = self.click_start_time + 120
            while self.inventory_menu.store.different_stamp_count():
                assert time.monotonic() < deadline, 'adoption did not complete'
                yield 0.03
            committed_flip = []

            def observed_completion(*_):
                if self.inventory_menu.store.different_stamp_count() == 0:
                    committed_flip.append(time.monotonic())
                    Window.unbind(on_flip=observed_completion)

            Window.bind(on_flip=observed_completion)
            yield from self.wait(
                lambda: bool(committed_flip), 'actual post-commit GL flip'
            )
            self.performance['confirmation_request_to_committed_flip_ms'] = (
                committed_flip[0] - self.click_start_time
            ) * 1000
            self.performance['completion_endpoint'] = (
                'First actual GL flip after committed stamp change, common to old/new. Not a claim that the old UI had the new 2000-piece success message.'
            )
            assert self.performance['adopted_count'] == 2000
            assert self.performance['adoption_work_ms'] > 0
        else:
            import cProfile, pstats

            profiler = cProfile.Profile()
            if mode == 'inventory_profile':
                profiler.enable()
            for iteration in range(1 if mode == 'inventory_profile' else 3):
                visible = []
                started = time.perf_counter()

                def flipped(*_):
                    if self.active_selector and self.selector_rows:
                        visible.append((time.perf_counter() - started) * 1000)
                        Window.unbind(on_flip=flipped)

                Window.bind(on_flip=flipped)
                self.inventory_menu.show_list('MODULE')
                yield from self.wait(lambda: bool(visible), 'list first actual flip')
                self.performance['list_open_ms'].append(visible[0])
                yield 0.5
                if iteration < 2 and mode != 'inventory_profile':
                    self.click(self.active_selector[3])
                    yield from self.wait_click(
                        lambda: self.active_selector is None, 'close list'
                    )
            if mode == 'inventory_profile':
                profiler.disable()
                with (out / 'OPEN_PROFILE.txt').open(
                    'w', encoding='utf-8', newline='\n'
                ) as stream:
                    pstats.Stats(profiler, stream=stream).sort_stats(
                        'cumulative'
                    ).print_stats(50)
                profiler.dump_stats(str(out / 'OPEN_PROFILE.pstats'))
                (out / 'PERFORMANCE.json').write_text(
                    json.dumps(self.performance, indent=2) + '\n',
                    encoding='utf-8',
                    newline='\n',
                )
                self.evidence.append(
                    {'case': 'PROFILE_ONLY', 'status': 'DIAGNOSTIC_NOT_TIMING_BASELINE'}
                )
                return
            scroll = self.active_selector[2]
            assert hasattr(scroll, 'rendered_rows') and hasattr(scroll, 'scroll_y')
            self.debug.frame_profiler.enabled = True
            profiles = []
            for direction in (1, -1, 1, -1):
                metrics = self.debug.scroll_observer.metrics
                old = {g['touch_id'] for g in metrics.recent}
                x, y = scroll.to_window(scroll.center_x, scroll.center_y)
                pointer(x, y)
                yield from self.wait(
                    lambda: (
                        abs(Window.mouse_pos[0] - x) <= 2
                        and abs(Window.mouse_pos[1] - y) <= 2
                    ),
                    'pointer ready',
                    3,
                )
                pointer(x, y, True)
                yield 0.02
                for step in range(1, 19):
                    pointer(x, y + direction * step * 3)
                    yield 0.016
                pointer(x, y + direction * 54, False)
                yield from self.wait(
                    lambda: metrics.current is None and not self.active_touches,
                    'scroll genuinely settled',
                    30,
                )
                found = [g for g in metrics.recent if g['touch_id'] not in old]
                assert found, 'No completed real scroll measurement'
                profiles.extend(deepcopy(found))
            self.performance['scroll_gestures'] = profiles
            self.performance['visible_pool_rows'] = len(self.selector_rows)
            assert len(self.selector_rows) < 30
        (out / 'PERFORMANCE.json').write_text(
            json.dumps(self.performance, ensure_ascii=False, indent=2) + '\n',
            encoding='utf-8',
            newline='\n',
        )
        self.evidence.append(
            {'case': 'PAIRED_NATIVE_PERFORMANCE', 'mode': mode, 'status': 'MEASURED'}
        )


app = Probe()
app.run()
assert app.result['status'] == 'PASS', app.result
