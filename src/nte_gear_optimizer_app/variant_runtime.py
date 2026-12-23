"""Test-build renderer experiments. Kivy stays the UI; calculation is untouched."""

from collections import Counter, deque
import threading
import time
import weakref

from .render_variants import VariantSettings, VSyncClockPolicy
from .sdl_swap import SDLSwap
from .variant_graphics import ScrollGraphics, activate_runtime


def load_gpu_finish():
    from kivy.graphics.opengl import glFinish

    return glFinish


class RenderVariantRuntime:
    def __init__(
        self,
        app,
        metadata,
        clock,
        window,
        profiler,
        observer,
        emit,
        platform,
        *,
        swap=None,
        timer=time.perf_counter,
        gpu_loader=load_gpu_finish,
    ):
        self.app, self.clock, self.window = app, clock, window
        self.profiler, self.observer, self.emit = profiler, observer, emit
        self.available = metadata.get('test_build') is True
        self.timer, self.thread = timer, threading.get_ident()
        self.gpu_loader = gpu_loader
        self.stopped = False
        self.scrolls, self.open_modals = weakref.WeakSet(), weakref.WeakSet()
        self.modals = weakref.WeakKeyDictionary()
        self.errors = deque(maxlen=32)
        self.selector_counts = Counter()
        self.gesture_counts = Counter()
        self.touch_epoch = 0
        self.gpu_finish_calls = 0
        self.gpu_function = None
        self.gpu_status = 'OFF'
        self.result_cull_override = None
        self.result_cull_pending = None
        self.result_cull_change_pending = False
        self.draw_probe_enabled = False
        self.draw_probe_preparations = 0
        self.draw_probe_before_calls = 0
        self.draw_probe_after_calls = 0
        self.draw_probe_pending = None
        self.draw_probe = None
        self.draw_probe_scroll = None
        self.gpu_failure = False
        self.idle_measurement = {'status': 'NOT_MEASURED'}
        self.idle_event = None
        self.policy = None
        self.baseline_native_swap = {'status': 'DISABLED_NON_TEST_BUILD'}
        self.original_attach = None
        self.settings = VariantSettings(self.available, self.apply, emit, self.busy)
        swap = swap if swap is not None else SDLSwap(platform)
        self.policy = VSyncClockPolicy(clock, swap, emit)
        self.vsync_preparation = None
        self.resume_preparation_pending = False
        self.prepare_vsync('startup')
        self.baseline_native_swap = dict(self.policy.native)
        self.original_attach = observer.attach

        def attach(scroll, label):
            result = self.original_attach(scroll, label)
            self.register_scroll(scroll, label)
            return result

        self.observed_attach = attach
        observer.attach = attach
        activate_runtime(self)

    def prepare_vsync(self, reason):
        if self.policy.active:
            self.resume_preparation_pending = True
            return
        self.resume_preparation_pending = False
        started = self.timer()
        try:
            self.policy.configure(True)
        except Exception as error:
            self.policy.suspend()
            self.error('standard_vsync', error)
        self.vsync_preparation = {
            'reason': reason,
            'duration_ms': (self.timer() - started) * 1000,
            'status': self.policy.status,
        }

    def start_snapshot(self):
        return {
            'standard_vsync': True,
            'clock': self.policy.snapshot(),
            'preparation': dict(self.vsync_preparation or {}),
            'scope': 'Cached state only; no native queries at slop crossing.',
        }

    def busy(self):
        return bool(
            self.app.active_touches or self.observer.metrics.current is not None
        )

    def error(self, operation, error):
        row = {
            'operation': operation,
            'type': type(error).__name__,
            'reason': str(error),
        }
        if not self.errors or self.errors[-1] != row:
            self.errors.append(row)
            self.emit('render_variant_unverified', **row)

    def register_scroll(self, scroll, label):
        if self.stopped:
            return
        existing = getattr(scroll, '_nte_render_scroll', None)
        if existing is not None and existing.runtime_ref() is self:
            existing.label = label
            existing.apply_standard()
            existing.parent_changed()
            return
        adapter = ScrollGraphics(self, scroll, label)
        scroll._nte_render_scroll = adapter
        self.scrolls.add(adapter)
        adapter.apply_standard()

    def request_result_cull(self, value):
        if value is not None and type(value) is not bool:
            raise ValueError('Result culling must be None/bool')
        if not self.available or self.stopped:
            return 'DISABLED_NON_TEST_BUILD'
        if self.busy():
            self.result_cull_pending = value
            self.result_cull_change_pending = True
            self.emit('result_draw_diagnostic_deferred', cull_override=value)
            return 'DEFERRED_GESTURE_ACTIVE'
        self.set_result_cull(value)
        return 'APPLIED'

    def set_result_cull(self, value):
        if not self.available or self.stopped or self.busy():
            return False
        if value is not None and type(value) is not bool:
            raise ValueError('Result culling must be None/bool')
        self.result_cull_override = value
        self.result_cull_pending = None
        self.result_cull_change_pending = False
        for adapter in self.scrolls:
            adapter.apply_standard()
        self.emit('result_draw_diagnostic', cull_override=value)
        return True

    def request_draw_probe(self, enabled):
        if type(enabled) is not bool:
            raise ValueError('Draw observation requires bool')
        if not self.available or self.stopped:
            return 'DISABLED_NON_TEST_BUILD'
        self.draw_probe_pending = enabled
        if self.busy():
            return 'DEFERRED_GESTURE_ACTIVE'
        return self.apply_draw_probe()

    def apply_draw_probe(self):
        if self.draw_probe_pending is None or self.busy():
            return 'NO_CHANGE'
        self.draw_probe_enabled = self.draw_probe_pending
        self.draw_probe_pending = None
        self.draw_probe = self.draw_probe_scroll = None
        if self.draw_probe_enabled:
            self.queue_current_inventory()
        self.emit('draw_observation_diagnostic', enabled=self.draw_probe_enabled)
        return 'APPLIED'

    def prepare_draw_probe(self):
        if not self.draw_probe_enabled:
            self.draw_probe = self.draw_probe_scroll = None
            return
        if not self.available or self.busy():
            return
        from .draw_probe import DrawProbe

        for adapter in self.scrolls:
            scroll = adapter.scroll_ref()
            body = getattr(scroll, '_viewport', None)
            if adapter.label == 'step4' and body is not None:
                self.draw_probe = DrawProbe()
                self.draw_probe.prepare(body)
                self.draw_probe_preparations += 1
                self.draw_probe_scroll = weakref.ref(scroll)
                return
        self.draw_probe = self.draw_probe_scroll = None

    def draw_before(self):
        if (
            not self.draw_probe_enabled
            or self.draw_probe is None
            or self.profiler.view_label != 'step4'
        ):
            return
        from .canvas_variants import window_rectangle, intersects

        scroll = self.draw_probe_scroll()
        if scroll is not None:
            self.draw_probe_before_calls += 1
            self.draw_probe.before(scroll, window_rectangle, intersects)

    def draw_after(self):
        if self.draw_probe_enabled and self.draw_probe is not None:
            self.draw_probe_after_calls += 1
            return self.draw_probe.after()
        return None

    def register_modal(self, popup):
        if self.stopped or popup in self.modals:
            return
        self.modals[popup] = True
        reference = weakref.ref(popup)

        def opened(*args):
            modal = reference()
            if modal is not None:
                self.open_modals.add(modal)
                self.queue_current_inventory()

        def dismissed(*args):
            modal = reference()
            if modal is not None:
                self.open_modals.discard(modal)
                self.queue_current_inventory()

        popup.bind(on_open=opened, on_dismiss=dismissed)
        if getattr(popup, '_is_open', False):
            opened()

    def queue_current_inventory(self):
        """Invalidate only; the established idle sampler performs the tree walk."""
        queue = getattr(self.profiler, 'queue_inventory', None)
        if self.stopped or not callable(queue):
            return
        step = getattr(getattr(self.app, 'vm', None), 'step', None)
        root, page = self.app.root_box, step + 1 if isinstance(step, int) else None
        for child in getattr(self.window, 'children', ()):
            if not any(c.__name__ == 'ModalView' for c in type(child).__mro__):
                continue
            if child not in self.open_modals:
                continue
            root, page = child, 'modal'
            selector = getattr(self.app, 'active_selector', None)
            debug = getattr(self.app, 'active_debug', None)
            if selector and selector[1] is child:
                page = 'selector:' + str(selector[0])
            elif debug and debug[0] is child:
                page = 'debug'
            break
        queue(root, page)

    def apply(self, flags):
        if self.stopped or not self.available:
            return
        old = self.settings.flags
        if flags['gpu_finish'] and not old['gpu_finish']:
            self.gpu_failure = False
            try:
                self.gpu_function = self.gpu_loader()
                self.gpu_status = 'REQUESTED_GL_FINISH_DIAGNOSTIC'
            except ImportError as error:
                self.gpu_status = 'UNVERIFIED_GL_FINISH_UNAVAILABLE'
                self.gpu_failure = True
                self.error('gpu_finish', error)
        elif not flags['gpu_finish']:
            self.gpu_status = 'OFF'
        self.queue_current_inventory()

    def idle(self):
        if self.resume_preparation_pending and not self.stopped and not self.busy():
            self.prepare_vsync('deferred_resume')
        if self.available and not self.stopped:
            self.settings.idle()
            self.apply_draw_probe()
            if self.result_cull_change_pending and not self.busy():
                self.set_result_cull(self.result_cull_pending)

    def begin_gesture(self):
        if not self.stopped:
            self.gesture_counts = self.selector_counts.copy()
            self.policy.begin()

    def note_touch(self):
        self.touch_epoch += 1
        # A newly available/resumed context is prepared on finger contact,
        # never after slop crossing or during an active gesture.
        if not self.stopped and not self.policy.ready and not self.policy.active:
            self.prepare_vsync('finger_contact_unverified_context')

    def end_gesture(self):
        if self.policy is not None:
            self.policy.end()

    def gpu_sync(self):
        if (
            not self.available
            or not self.settings.flags['gpu_finish']
            or self.gpu_failure
            or self.stopped
        ):
            return None
        if threading.get_ident() != self.thread:
            self.gpu_status = 'UNVERIFIED_WRONG_GL_THREAD'
            return None
        start = self.timer()
        try:
            self.gpu_finish_calls += 1
            self.gpu_function()
            self.gpu_status = 'MEASURED_GL_FINISH_WALL'
        except Exception as error:
            self.gpu_status = 'UNVERIFIED_GL_FINISH_FAILED'
            self.gpu_failure = True
            self.error('gpu_finish', error)
            return None
        return start, self.timer()

    def note_selector(self, kind):
        if self.available and not self.stopped:
            self.selector_counts[kind] += 1

    def gesture_snapshot(self):
        result = self.snapshot()
        result['selector_cost_delta'] = dict(self.selector_counts - self.gesture_counts)
        return result

    def start_idle_measurement(self, seconds=5):
        if self.stopped:
            return
        if self.idle_event is not None:
            self.idle_event.cancel()
        self.idle_measurement = {
            'status': 'WAITING_FOR_IDLE',
            'seconds_requested': seconds,
        }

        def begin(dt):
            if self.busy():
                self.idle_measurement = {'status': 'UNVERIFIED_TOUCH_ACTIVE'}
                return
            start, flips = self.timer(), self.profiler.flips_total
            gpu_calls = self.gpu_finish_calls
            epoch = self.touch_epoch
            size = tuple(self.window.size)
            state = self.snapshot()
            self.idle_measurement = {
                'status': 'MEASURING',
                'seconds_requested': seconds,
            }

            def finish(dt):
                elapsed = self.timer() - start
                drawn = self.profiler.flips_total - flips
                status = 'MEASURED_NO_FORCED_REDRAW'
                if self.touch_epoch != epoch or self.busy():
                    status = 'UNVERIFIED_INPUT_DURING_MEASUREMENT'
                elif state['combination'] != self.settings.snapshot()['combination']:
                    status = 'UNVERIFIED_VARIANT_CHANGED'
                elif size != tuple(self.window.size):
                    status = 'UNVERIFIED_WINDOW_CHANGED'
                self.idle_measurement = {
                    'status': status,
                    'elapsed_seconds': elapsed,
                    'flips': drawn,
                    'gpu_finish_calls': self.gpu_finish_calls - gpu_calls,
                    'flips_per_second': drawn / elapsed if elapsed > 0 else None,
                    'variant_state': state,
                    'effective_maxfps': self.clock._max_fps,
                    'scope': 'Actual Window.flip calls, not power consumption or physical presentation.',
                }
                self.emit('render_variant_idle_measurement', **self.idle_measurement)

            self.idle_event = self.clock.schedule_once(finish, seconds)

        # Exclude menu dismissal and the existing 0.5s scrollbar fade animation.
        self.idle_event = self.clock.schedule_once(begin, 1.2)

    def suspend(self):
        self.observer.metrics.finish()
        if self.policy is not None:
            self.policy.suspend()
        if self.settings.flags['gpu_finish']:
            self.gpu_status = 'UNVERIFIED_CONTEXT_RESUME_REQUIRED'
        if self.idle_event is not None:
            self.idle_event.cancel()
            self.idle_measurement = {'status': 'UNVERIFIED_APP_PAUSED'}

    def resume(self):
        if self.policy is not None and self.policy.enabled:
            self.clock.schedule_once(lambda dt: self.prepare_vsync('resume'), 0)
        if self.settings.flags['gpu_finish'] and self.gpu_function is not None:
            self.gpu_failure = False
            self.gpu_status = 'REQUESTED_GL_FINISH_AFTER_RESUME'

    def snapshot(self):
        return {
            **self.settings.snapshot(),
            'standard_vsync': True,
            'vsync_preparation': dict(self.vsync_preparation or {}),
            'clock': self.policy.snapshot() if self.policy is not None else None,
            'baseline_native_swap': self.baseline_native_swap,
            'gpu_status': self.gpu_status,
            'gpu_finish_calls': self.gpu_finish_calls,
            'timing_perturbed': self.settings.flags['gpu_finish']
            or self.draw_probe_enabled,
            'standard_cull_offscreen': True,
            'result_cull_override': self.result_cull_override,
            'result_cull_pending': self.result_cull_pending,
            'result_cull_change_pending': self.result_cull_change_pending,
            'draw_probe_enabled': self.draw_probe_enabled,
            'draw_probe_calls': {
                'prepare': self.draw_probe_preparations,
                'before': self.draw_probe_before_calls,
                'after': self.draw_probe_after_calls,
            },
            'draw_probe_pending': self.draw_probe_pending,
            'result_draw_observation': self.draw_probe_enabled
            and self.draw_probe is not None,
            'result_texture_warmup': self.app.result_warmup.snapshot()
            if getattr(self.app, 'result_warmup', None) is not None
            else None,
            'scroll_graphics': sorted(
                (row for view in self.scrolls if (row := view.snapshot()) is not None),
                key=lambda row: row['scroll'],
            ),
            'selector_cost_counts': dict(self.selector_counts),
            'errors': list(self.errors),
        }

    def stop(self):
        if self.stopped:
            return
        if self.idle_event is not None:
            self.idle_event.cancel()
        if self.policy is not None:
            self.policy.stop()
        for adapter in list(self.scrolls):
            adapter.stop()
        if self.original_attach is not None:
            self.observer.attach = self.original_attach
        activate_runtime(None)
        self.stopped = True
