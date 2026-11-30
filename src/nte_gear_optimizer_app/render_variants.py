"""Pure, reversible test-build settings. No model values or UI dependencies."""

import math

VARIANT_LABELS = {
    'vsync_only': 'Bildtakt nur über VSync',
    'gpu_finish': 'GPU-Warten messen (beeinflusst den Takt)',
    'opaque_background': 'Deckender Hintergrund',
    'scissor': 'Scissor statt Stencil',
    'flat_surfaces': 'Einfache Flächen',
    'cull_offscreen': 'Unsichtbares nicht zeichnen',
}


def combination_key(flags):
    return '+'.join(name for name in VARIANT_LABELS if flags.get(name)) or 'BASELINE'


class VariantSettings:
    def __init__(self, available, apply, emit, busy):
        self.available = available is True
        self.apply, self.emit, self.busy = apply, emit, busy
        self.flags = dict.fromkeys(VARIANT_LABELS, False)
        self.pending = None

    def request(self, name, enabled):
        if name not in VARIANT_LABELS or type(enabled) is not bool:
            raise ValueError('Unknown variant or non-boolean flag')
        if not self.available:
            return 'DISABLED_NON_TEST_BUILD'
        flags = dict(self.pending if self.pending is not None else self.flags)
        flags[name] = enabled
        return self.request_flags(flags)

    def request_flags(self, flags):
        if set(flags) != set(VARIANT_LABELS) or any(
            type(v) is not bool for v in flags.values()
        ):
            raise ValueError('Variant set must contain all six boolean flags')
        if not self.available:
            return 'DISABLED_NON_TEST_BUILD'
        if self.busy():
            self.pending = dict(flags)
            self.emit('render_variants_deferred', flags=dict(flags))
            return 'DEFERRED_GESTURE_ACTIVE'
        if flags == self.flags:
            self.pending = None
            return 'UNCHANGED'
        self.apply(dict(flags))
        self.flags = dict(flags)
        self.pending = None
        self.emit('render_variants_changed', **self.snapshot())
        return 'APPLIED'

    def idle(self):
        if self.pending is not None and not self.busy():
            return self.request_flags(self.pending)
        return 'NO_PENDING_CHANGE'

    def reset(self):
        return self.request_flags(dict.fromkeys(VARIANT_LABELS, False))

    def snapshot(self):
        return {
            'available': self.available,
            'flags': dict(self.flags),
            'combination': combination_key(self.flags),
            'pending': dict(self.pending) if self.pending is not None else None,
            'device_effectiveness': 'UNVERIFIED_PENDING_DEVICE_AB',
        }


class VSyncClockPolicy:
    """No unbounded idle loop; cached native proof is refreshed only at idle."""

    def __init__(self, clock, swap, emit):
        self.clock, self.swap, self.emit = clock, swap, emit
        self.original_fps = clock._max_fps
        self.original_swap = None
        self.original_context = None
        self.enabled = False
        self.active = False
        self.ready = False
        self.changed_swap = False
        self.restore_status = 'NOT_NEEDED'
        self.status = 'BASELINE'
        self.native = {'status': 'NOT_QUERIED'}

    def configure(self, enabled):
        if self.active:
            raise RuntimeError('Variant changes must wait until the gesture ends')
        self.end()
        self.enabled = enabled is True
        if not self.enabled:
            restored = self.restore_swap()
            self.ready = False
            self.status = 'BASELINE' if restored else 'UNVERIFIED_BASELINE_SWAP_RESTORE'
            return
        self.refresh()

    def refresh(self):
        if self.active:
            raise RuntimeError('Native swap probe is forbidden during a gesture')
        self.clock._max_fps = self.original_fps
        self.ready = False
        if not self.enabled:
            return
        if (
            not isinstance(self.original_fps, (int, float))
            or not math.isfinite(self.original_fps)
            or self.original_fps <= 0
        ):
            self.status = 'UNVERIFIED_BASELINE_CLOCK_LIMIT'
            return
        self.native = self.swap.read()
        if self.native.get('status') != 'READ_CURRENT_CONTEXT':
            self.status = 'UNVERIFIED_VSYNC_UNAVAILABLE'
            return
        interval = self.native['interval']
        context = self.native.get('context')
        if self.original_swap is None or context != self.original_context:
            self.original_swap = interval
            self.original_context = context
            self.changed_swap = False
        if interval != 1:
            self.changed_swap = True
            result = self.swap.set(1)
            self.native = result
            if (
                result.get('status') != 'SET_AND_READ_CURRENT_CONTEXT'
                or result.get('interval') != 1
            ):
                self.status = 'UNVERIFIED_VSYNC_UNAVAILABLE'
                return
        self.ready = True
        self.status = 'VSYNC_GESTURE_ONLY_IDLE_LIMIT_RESTORED'

    def begin(self):
        self.active = True
        if self.enabled and self.ready:
            self.clock._max_fps = 0

    def end(self):
        self.active = False
        self.clock._max_fps = self.original_fps

    def suspend(self):
        self.end()
        self.ready = False
        self.status = 'UNVERIFIED_CONTEXT_RESUME_REQUIRED'

    def restore_swap(self):
        if self.changed_swap and self.original_swap is not None:
            result = self.swap.set(self.original_swap)
            if (
                result.get('status') != 'SET_AND_READ_CURRENT_CONTEXT'
                or result.get('interval') != self.original_swap
            ):
                self.restore_status = 'UNVERIFIED_RESTORE_FAILED'
                self.emit('render_variant_restore_unverified', result=result)
                return False
            self.changed_swap = False
            self.restore_status = 'RESTORED'
        return True

    def stop(self):
        self.end()
        self.restore_swap()
        self.enabled = self.ready = False

    def snapshot(self):
        return {
            'requested': self.enabled,
            'active_gesture': self.active,
            'original_maxfps': self.original_fps,
            'original_context': self.original_context,
            'effective_maxfps': self.clock._max_fps,
            'native_swap': dict(self.native),
            'status': self.status,
            'restore_status': self.restore_status,
            'idle_policy': 'Restore original Clock limiter; never force canvas redraw',
            'scope': 'SDL interval is a driver report, not proof of physical presentation timing.',
        }
