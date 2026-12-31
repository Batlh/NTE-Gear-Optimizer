"""Hosted equal OS-pointer swipes; raw swapped-frame proxy, never display time."""

from pathlib import Path
import copy, ctypes, json, os, sys, threading, time

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
ROOT, OUT, FIXTURES = map(Path, sys.argv[1:4])
source = Path(__file__).with_name('benchmark_windows.py')
raw = source.read_text(encoding='utf-8').split('\napp = Probe()')[0]
sys.argv = [str(source), str(ROOT), str(OUT), str(FIXTURES), 'scroll']
ns = {'__file__': str(source), '__name__': '_d5c_scroll'}
exec(compile(raw, str(source), 'exec'), ns)
Base, Window, Clock = ns['Probe'], ns['Window'], ns['Clock']


class Probe(Base):
    def build(self):
        self.scroll_samples = []
        self.gesture = None
        self.pointer_error = None
        return super().build()

    def on_start(self):
        super().on_start()
        Window.flip = self.scroll_flip

    def scroll_flip(self, *args, **kwargs):
        g = self.gesture
        if g is not None:
            s = self.inventory_menu.console.selector
            offset = max(0, len(s.entries) * s.stride - s.height) * (1 - s.scroll_y)
            before = time.perf_counter()
        result = self.original_flip(*args, **kwargs)
        if g is not None:
            g['frames'].append(
                {
                    't': time.perf_counter(),
                    'offset': offset,
                    'phase': 'finger' if g.get('released') is None else 'inertia',
                    'draw_dispatch_ms': (before - self.draw_start) * 1000
                    if self.draw_start is not None
                    else None,
                }
            )
        return result

    def real_swipe(self, start, end):
        from ctypes import wintypes

        api = ctypes.windll.user32
        api.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        api.FindWindowW.restype = wintypes.HWND
        api.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
        hwnd = api.FindWindowW(None, self.title)
        assert hwnd
        origin = wintypes.POINT(0, 0)
        assert api.ClientToScreen(hwnd, ctypes.byref(origin))
        points = [
            (round(origin.x + x), round(origin.y + Window.height - y))
            for x, y in (start, end)
        ]
        g = self.gesture

        def inject():
            try:
                api.SetCursorPos(*points[0])
                time.sleep(0.06)
                api.mouse_event(0x0002, 0, 0, 0, 0)
                g['down'] = time.perf_counter()
                for i in range(1, 97):
                    time.sleep(max(0, g['down'] + i / 120 - time.perf_counter()))
                    api.SetCursorPos(
                        *[
                            round(a + (b - a) * i / 96)
                            for a, b in zip(points[0], points[1])
                        ]
                    )
                    g['input'].append({'t': time.perf_counter(), 'step': i})
                api.mouse_event(0x0004, 0, 0, 0, 0)
                g['released'] = time.perf_counter()
            except Exception as error:
                self.pointer_error = repr(error)
                api.mouse_event(0x0004, 0, 0, 0, 0)

        threading.Thread(target=inject, daemon=True).start()

    def scenarios(self):
        yield 0.3
        policy = self.debug.variants.policy
        policy.enabled = False
        policy.ready = False
        policy.original_fps = 0
        self.debug.variants.prepare_vsync = lambda reason: None
        Clock._max_fps = 0
        self.vsync_start = policy.swap.set(0)
        assert self.vsync_start.get('interval') == 0
        for group in ('A', 'B', 'D'):
            if group != 'A':
                self.inventory_menu.console.close()
                self.seed(group)
                self.inventory_menu.store = None
                self.inventory_menu.console.store = None
            self.inventory_menu.ensure(lambda: None)
            yield from self.wait(
                lambda: (
                    self.inventory_menu.store is not None
                    and not self.inventory_menu.loading
                ),
                'Load synthetic stock',
                60,
            )
            yield from self.ensure_console()
            c = self.inventory_menu.console
            s = c.selector
            for position in (0, 350):
                for repeat in range(5):
                    extent = max(0, len(s.entries) * s.stride - s.height)
                    s.scroll_y = 1 - position * s.stride / max(1, extent)
                    yield 0.15
                    x, low = s.to_window(s.center_x, s.y + 40)
                    distance = min(180, s.height - 80)
                    assert distance >= 54, (
                        'Viewport cannot contain the prescribed equal swipe'
                    )
                    high = low + distance
                    yield from self.position_gesture((x, low), (x, high))
                    metrics = self.debug.scroll_observer.metrics
                    prior = {row['touch_id'] for row in metrics.recent}
                    self.pending = {'touch': None, 'spans': []}
                    self.gesture = {
                        'group': group,
                        'position': position,
                        'repeat': repeat,
                        'warmup': repeat < 2,
                        'requested_distance_px': distance,
                        'frames': [],
                        'input': [],
                        'released': None,
                        'offset_before': extent * (1 - s.scroll_y),
                    }
                    self.real_swipe((x, low), (x, high))
                    yield from self.wait(
                        lambda: (
                            self.pointer_error is not None
                            or self.gesture['released'] is not None
                        ),
                        'OS finger release',
                        5,
                    )
                    assert self.pointer_error is None, self.pointer_error
                    yield from self.wait(
                        lambda: metrics.current is None and not self.active_touches,
                        'Real kinetic scrolling settled',
                        30,
                    )
                    matched = [
                        copy.deepcopy(row)
                        for row in metrics.recent
                        if row['touch_id'] not in prior
                        and row['scroll'] == 'console_modules'
                    ]
                    assert matched, 'No actual console movement was observed'
                    self.gesture['metrics'] = matched
                    self.gesture['sections'] = self.pending['spans']
                    self.gesture['offset_after'] = extent * (1 - s.scroll_y)
                    assert (
                        self.gesture['offset_after']
                        > self.gesture['offset_before'] + 10
                    )
                    assert not c.root.drag
                    self.scroll_samples.append(self.gesture)
                    self.pending = None
                    self.gesture = None
        self.vsync_end = policy.swap.read()
        assert self.vsync_end['interval'] == 0

    def finish(self):
        self.result['scroll_samples'] = self.scroll_samples
        self.result['pending_scroll'] = self.gesture
        self.pending = None
        super().finish()


app = Probe()
app.run()
assert app.result['status'] == 'PASS', 'See retained scroll result.json: ' + str(OUT)
