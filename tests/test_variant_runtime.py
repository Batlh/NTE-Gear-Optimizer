from types import SimpleNamespace

from nte_gear_optimizer_app.variant_runtime import RenderVariantRuntime


class Canvas:
    def __init__(self, children=()):
        self.children = list(children)

    def remove(self, child):
        self.children.remove(child)

    def insert(self, index, child):
        self.children.insert(index, child)

    def indexof(self, child):
        return self.children.index(child) if child in self.children else -1


class Event:
    def __init__(self, fn, delay):
        self.fn, self.delay, self.cancelled = fn, delay, False

    def cancel(self):
        self.cancelled = True


class Clock:
    _max_fps = 120

    def __init__(self):
        self.events = []

    def schedule_once(self, fn, delay):
        event = Event(fn, delay)
        self.events.append(event)
        return event


class Swap:
    def __init__(self):
        self.calls = 0

    def read(self):
        self.calls += 1
        return {'status': 'READ_CURRENT_CONTEXT', 'context': 123, 'interval': 1}

    def set(self, value):
        return {
            'status': 'SET_AND_READ_CURRENT_CONTEXT',
            'context': 123,
            'interval': value,
        }


def runtime(available=True, gpu=None):
    clock, swap, now, events = Clock(), Swap(), [0.0], []
    root = object()
    app = SimpleNamespace(active_touches=set(), root_box=SimpleNamespace(canvas=root))
    window = SimpleNamespace(canvas=Canvas([root]), size=(1080, 1920))
    profiler = SimpleNamespace(flips_total=2)
    observer = SimpleNamespace(
        attach=lambda *a: None,
        metrics=SimpleNamespace(current=None, finish=lambda: None),
    )
    r = RenderVariantRuntime(
        app,
        {'test_build': available},
        clock,
        window,
        profiler,
        observer,
        lambda *a, **k: events.append((a, k)),
        'android',
        swap=swap,
        timer=lambda: now[0],
        gpu_loader=lambda: gpu if gpu is not None else (lambda: None),
    )
    return r, clock, swap, now, events


def test_non_test_build_never_queries_native_swap_or_enables_gpu():
    r, clock, swap, now, events = runtime(False)
    assert swap.calls == 0
    assert r.settings.request('vsync_only', True) == 'DISABLED_NON_TEST_BUILD'
    assert r.gpu_sync() is None
    assert r.snapshot()['combination'] == 'BASELINE'
    r.stop()


def test_runtime_keeps_clock_limiter_at_idle_and_during_deferred_changes():
    r, clock, swap, now, events = runtime()
    r.settings.request('vsync_only', True)
    assert clock._max_fps == 120
    r.observer.metrics.current = {'slop_crossed': 1}
    r.begin_gesture()
    assert clock._max_fps == 0
    assert r.settings.request('vsync_only', False) == 'DEFERRED_GESTURE_ACTIVE'
    assert r.settings.flags['vsync_only']
    r.end_gesture()
    r.observer.metrics.current = None
    r.idle()
    assert clock._max_fps == 120 and not r.settings.flags['vsync_only']
    r.stop()


def test_gpu_wait_measurement_is_explicit_and_never_calls_gpu_when_off():
    calls = []
    r, clock, swap, now, events = runtime(
        gpu=lambda: (calls.append(True), now.__setitem__(0, now[0] + 0.003))
    )
    assert r.gpu_sync() is None and not calls
    r.settings.request('gpu_finish', True)
    assert r.gpu_sync() == (0.0, 0.003)
    assert calls == [True]
    assert r.snapshot()['timing_perturbed']
    assert r.snapshot()['gpu_status'] == 'MEASURED_GL_FINISH_WALL'
    r.settings.request('gpu_finish', False)
    assert r.gpu_sync() is None and calls == [True]
    r.stop()


def test_gpu_failure_is_visible_and_does_not_repeat_exceptions_every_frame():
    calls = []

    def fail():
        calls.append(True)
        raise RuntimeError('GL unavailable')

    r, clock, swap, now, events = runtime(gpu=fail)
    r.settings.request('gpu_finish', True)
    assert r.gpu_sync() is None
    assert r.gpu_sync() is None
    assert calls == [True]
    assert r.snapshot()['gpu_status'] == 'UNVERIFIED_GL_FINISH_FAILED'
    assert len(r.snapshot()['errors']) == 1
    r.stop()


def test_idle_probe_reads_actual_flip_count_without_requesting_any_draw():
    r, clock, swap, now, events = runtime()
    r.settings.request('vsync_only', True)
    r.start_idle_measurement(5)
    assert clock.events[-1].delay == 1.2
    now[0] = 1.2
    clock.events[-1].fn(0)
    assert clock.events[-1].delay == 5
    now[0] = 6.2
    r.profiler.flips_total = 3
    clock.events[-1].fn(0)
    assert r.idle_measurement['status'] == 'MEASURED_NO_FORCED_REDRAW'
    assert r.idle_measurement['flips'] == 1
    assert r.idle_measurement['flips_per_second'] == 0.2
    assert clock._max_fps == 120
    r.stop()


def test_touches_during_idle_probe_invalidate_the_idle_claim():
    r, clock, swap, now, events = runtime()
    r.start_idle_measurement(5)
    now[0] = 1.2
    clock.events[-1].fn(0)
    r.note_touch()
    now[0] = 6.2
    clock.events[-1].fn(0)
    assert r.idle_measurement['status'] == 'UNVERIFIED_INPUT_DURING_MEASUREMENT'
    r.stop()


def test_pause_restores_clock_limit_and_invalidates_idle_measurement():
    r, clock, swap, now, events = runtime()
    r.settings.request('vsync_only', True)
    r.begin_gesture()
    assert clock._max_fps == 0
    r.start_idle_measurement()
    r.suspend()
    assert clock._max_fps == 120
    assert r.idle_measurement['status'] == 'UNVERIFIED_APP_PAUSED'
    r.resume()
    assert clock.events[-1].delay == 0
    clock.events[-1].fn(0)
    assert r.policy.ready
    r.stop()


def test_selector_costs_are_deltas_for_the_current_gesture():
    r, clock, swap, now, events = runtime()
    r.note_selector('refresh_view_attrs')
    r.begin_gesture()
    r.note_selector('refresh_view_attrs')
    r.note_selector('texture_changes')
    assert r.gesture_snapshot()['selector_cost_delta'] == {
        'refresh_view_attrs': 1,
        'texture_changes': 1,
    }
    r.end_gesture()
    r.stop()
