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


def test_normal_build_has_standard_policy_but_no_gpu_switch():
    r, clock, swap, now, events = runtime(False)
    assert swap.calls > 0 and r.policy.ready
    assert r.settings.request('gpu_finish', True) == 'DISABLED_NON_TEST_BUILD'
    assert r.gpu_sync() is None
    assert r.snapshot()['combination'] == 'STANDARD_VSYNC_CULL'
    assert r.snapshot()['standard_cull_offscreen']
    r.stop()


def test_deferred_diagnostic_change_never_disables_standard_vsync():
    r, clock, swap, now, events = runtime()
    assert clock._max_fps == 120
    r.observer.metrics.current = {'slop_crossed': 1}
    r.begin_gesture()
    assert clock._max_fps == 0
    assert r.settings.request('gpu_finish', True) == 'DEFERRED_GESTURE_ACTIVE'
    r.end_gesture()
    r.observer.metrics.current = None
    r.idle()
    assert clock._max_fps == 120 and r.settings.flags['gpu_finish']
    assert r.policy.enabled
    r.settings.reset()
    assert r.policy.enabled and clock._max_fps == 120
    r.stop()


def test_gpu_wait_is_explicit_and_never_called_when_off():
    calls = []
    r, clock, swap, now, events = runtime(
        gpu=lambda: (calls.append(True), now.__setitem__(0, now[0] + 0.003))
    )
    assert r.gpu_sync() is None and not calls
    r.settings.request('gpu_finish', True)
    assert r.gpu_sync() == (0.0, 0.003)
    assert calls == [True] and r.snapshot()['timing_perturbed']
    r.settings.reset()
    assert r.gpu_sync() is None and calls == [True]
    r.stop()


def test_gpu_failure_is_visible_and_latched_without_repeated_exceptions():
    calls = []

    def fail():
        calls.append(True)
        raise RuntimeError('GL unavailable')

    r, clock, swap, now, events = runtime(gpu=fail)
    r.settings.request('gpu_finish', True)
    assert r.gpu_sync() is None and r.gpu_sync() is None
    assert (
        calls == [True] and r.snapshot()['gpu_status'] == 'UNVERIFIED_GL_FINISH_FAILED'
    )
    r.stop()


def test_idle_counts_actual_flips_without_requesting_draw():
    r, clock, swap, now, events = runtime()
    r.start_idle_measurement(5)
    assert clock.events[-1].delay == 1.2
    now[0] = 1.2
    clock.events[-1].fn(0)
    now[0] = 6.2
    r.profiler.flips_total = 3
    clock.events[-1].fn(0)
    assert r.idle_measurement['status'] == 'MEASURED_NO_FORCED_REDRAW'
    assert r.idle_measurement['flips'] == 1 and clock._max_fps == 120
    r.stop()


def test_touch_invalidates_idle_claim():
    r, clock, swap, now, events = runtime()
    r.start_idle_measurement(5)
    now[0] = 1.2
    clock.events[-1].fn(0)
    r.note_touch()
    now[0] = 6.2
    clock.events[-1].fn(0)
    assert r.idle_measurement['status'] == 'UNVERIFIED_INPUT_DURING_MEASUREMENT'
    r.stop()


def test_pause_restores_clock_and_invalidates_idle():
    r, clock, swap, now, events = runtime()
    r.begin_gesture()
    assert clock._max_fps == 0
    r.start_idle_measurement()
    r.suspend()
    assert clock._max_fps == 120
    assert r.idle_measurement['status'] == 'UNVERIFIED_APP_PAUSED'
    r.resume()
    clock.events[-1].fn(0)
    assert r.policy.ready
    r.stop()


def test_selector_costs_remain_per_gesture():
    r, clock, swap, now, events = runtime()
    r.note_selector('refresh_view_attrs')
    r.begin_gesture()
    r.note_selector('texture_changes')
    assert r.gesture_snapshot()['selector_cost_delta'] == {'texture_changes': 1}
    r.end_gesture()
    r.stop()


def test_result_culling_override_is_test_only_and_never_switches_in_gesture():
    normal, *_ = runtime(False)
    assert not normal.set_result_cull(False)
    assert normal.result_cull_override is None
    normal.stop()
    r, *_ = runtime()
    r.app.active_touches.add(1)
    assert not r.set_result_cull(False)
    assert r.result_cull_override is None
    r.app.active_touches.clear()
    assert r.set_result_cull(False) and r.result_cull_override is False
    assert r.set_result_cull(None) and r.result_cull_override is None
    r.stop()


def test_real_button_request_waits_for_contact_end_and_is_not_silently_discarded():
    r, *_ = runtime()
    r.app.active_touches.add('menu-button')
    assert r.request_result_cull(False) == 'DEFERRED_GESTURE_ACTIVE'
    assert r.result_cull_override is None and r.result_cull_change_pending
    r.idle()
    assert r.result_cull_override is None
    r.app.active_touches.clear()
    r.idle()
    assert r.result_cull_override is False and not r.result_cull_change_pending
    r.app.active_touches.add('menu-button')
    r.request_result_cull(True)
    r.request_result_cull(None)
    r.app.active_touches.clear()
    r.idle()
    assert r.result_cull_override is None
    r.stop()


def test_card_texture_observation_defaults_off_and_never_touches_tree_or_probe():
    r, clock, swap, now, events = runtime()
    assert not r.draw_probe_enabled

    class Forbidden:
        def before(self, *args):
            raise AssertionError('Observer called while disabled')

        def after(self):
            raise AssertionError('Observer called while disabled')

    r.draw_probe = Forbidden()
    r.draw_before()
    assert r.draw_after() is None
    r.prepare_draw_probe()
    assert r.draw_probe is None
    r.stop()


def test_observation_switch_is_test_only_and_waits_for_contact_end():
    normal, clock, swap, now, events = runtime(False)
    assert normal.request_draw_probe(True) == 'DISABLED_NON_TEST_BUILD'
    normal.stop()
    r, clock, swap, now, events = runtime()
    r.app.active_touches.add(1)
    assert r.request_draw_probe(True) == 'DEFERRED_GESTURE_ACTIVE'
    r.idle()
    assert not r.draw_probe_enabled
    r.app.active_touches.clear()
    r.idle()
    assert r.draw_probe_enabled and r.draw_probe_pending is None
    assert r.snapshot()['timing_perturbed']
    r.request_draw_probe(False)
    assert not r.draw_probe_enabled and r.draw_probe is None
    r.stop()


def test_runtime_snapshot_omits_collected_view_only():
    r, clock, swap, now, events = runtime()

    class Observation:
        def __init__(self, value):
            self.value = value
            self.stopped = False

        def snapshot(self):
            return self.value

        def stop(self):
            self.stopped = True

    gone = Observation(None)
    live = Observation({'scroll': 'active', 'original_stencil_preserved': False})
    r.scrolls.add(gone)
    r.scrolls.add(live)
    assert r.snapshot()['scroll_graphics'] == [live.value]
    # A real live stencil mismatch must not be hidden with the stale observer.
    assert not r.snapshot()['scroll_graphics'][0]['original_stencil_preserved']
    r.stop()
    assert gone.stopped and live.stopped
