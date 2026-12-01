"""Test-build renderer experiments. Kivy stays the UI; calculation is untouched."""

from collections import Counter, deque
import threading
import time
import weakref

from .canvas_variants import CanvasPresence
from .render_variants import VARIANT_LABELS, VariantSettings, VSyncClockPolicy
from .sdl_swap import SDLSwap
from .variant_graphics import FlatSurface, ScrollGraphics, activate_runtime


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
        self.surfaces, self.scrolls, self.open_modals = (
            weakref.WeakSet(),
            weakref.WeakSet(),
            weakref.WeakSet(),
        )
        self.modals = weakref.WeakKeyDictionary()
        self.errors = deque(maxlen=32)
        self.selector_counts = Counter()
        self.gesture_counts = Counter()
        self.touch_epoch = 0
        self.gpu_finish_calls = 0
        self.gpu_function = None
        self.gpu_status = 'OFF'
        self.gpu_failure = False
        self.idle_measurement = {'status': 'NOT_MEASURED'}
        self.idle_event = None
        self.policy = None
        self.baseline_native_swap = {'status': 'DISABLED_NON_TEST_BUILD'}
        self.root_presence = None
        self.original_attach = None
        self.settings = VariantSettings(self.available, self.apply, emit, self.busy)
        swap = swap if swap is not None else SDLSwap(platform)
        self.policy = VSyncClockPolicy(clock, swap, emit)
        self.vsync_preparation = None
        self.resume_preparation_pending = False
        self.prepare_vsync('startup')
        self.baseline_native_swap = dict(self.policy.native)
        if not self.available:
            return
        self.root_presence = CanvasPresence(window.canvas, app.root_box.canvas)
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

    def register_surface(self, widget, kind):
        existing = getattr(widget, '_nte_render_surface', None)
        if existing is not None and existing.runtime_ref() is self:
            return
        adapter = FlatSurface(self, widget, kind)
        widget._nte_render_surface = adapter
        self.surfaces.add(adapter)
        adapter.apply_flags(self.settings.flags)

    def register_scroll(self, scroll, label):
        if not self.available or self.stopped:
            return
        existing = getattr(scroll, '_nte_render_scroll', None)
        if existing is not None and existing.runtime_ref() is self:
            existing.label = label
            existing.parent_changed()
            return
        adapter = ScrollGraphics(self, scroll, label)
        scroll._nte_render_scroll = adapter
        self.scrolls.add(adapter)
        adapter.apply_flags(self.settings.flags)

    def register_modal(self, popup):
        if not self.available or self.stopped or popup in self.modals:
            return
        self.modals[popup] = tuple(popup.overlay_color)
        reference = weakref.ref(popup)

        def opened(*args):
            modal = reference()
            if modal is not None:
                self.open_modals.add(modal)
                self.modal_flags(modal, self.settings.flags)
                self.update_root_visibility(self.settings.flags)
                self.queue_current_inventory()

        def dismissed(*args):
            modal = reference()
            if modal is not None:
                self.open_modals.discard(modal)
                self.update_root_visibility(self.settings.flags)
                self.queue_current_inventory()

        popup.bind(on_open=opened, on_dismiss=dismissed)
        if getattr(popup, '_is_open', False):
            opened()
        else:
            self.modal_flags(popup, self.settings.flags)

    def queue_current_inventory(self):
        """Invalidate only; the established idle sampler performs the tree walk."""
        queue = getattr(self.profiler, 'queue_inventory', None)
        if not self.available or self.stopped or not callable(queue):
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

    def modal_flags(self, popup, flags):
        from .design_tokens import rgba

        popup.overlay_color = (
            rgba('background') if flags['opaque_background'] else self.modals[popup]
        )

    def update_root_visibility(self, flags):
        if self.root_presence is None:
            return
        if flags['opaque_background'] and flags['cull_offscreen'] and self.open_modals:
            self.root_presence.hide()
        else:
            self.root_presence.restore()

    def apply_graphics(self, flags):
        for adapter in list(self.surfaces):
            adapter.apply_flags(flags)
        for adapter in list(self.scrolls):
            adapter.apply_flags(flags)
        for popup in list(self.modals):
            self.modal_flags(popup, flags)
        self.update_root_visibility(flags)

    def apply(self, flags):
        if self.stopped or not self.available:
            return
        old = self.settings.flags
        try:
            self.apply_graphics(flags)
        except Exception as error:
            self.error('apply', error)
            self.apply_graphics(old)
            raise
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
        if not self.available or self.stopped:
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
            'timing_perturbed': self.settings.flags['gpu_finish'],
            'flat_surfaces': sum(x.enabled for x in self.surfaces),
            'registered_surfaces': len(self.surfaces),
            'scroll_graphics': sorted(
                (x.snapshot() for x in self.scrolls), key=lambda x: x['scroll']
            ),
            'opaque_modals': len(self.open_modals)
            if self.settings.flags['opaque_background']
            else 0,
            'hidden_root': bool(self.root_presence and self.root_presence.hidden),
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
        for adapter in list(self.surfaces):
            adapter.restore()
        for adapter in list(self.scrolls):
            adapter.stop()
        for popup, color in list(self.modals.items()):
            popup.overlay_color = color
        if self.root_presence is not None:
            self.root_presence.restore()
        if self.original_attach is not None:
            self.observer.attach = self.original_attach
        if self.available:
            activate_runtime(None)
        self.stopped = True
