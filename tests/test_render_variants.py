from types import SimpleNamespace
import threading

import pytest

from nte_gear_optimizer_app.render_variants import (
    VARIANT_LABELS,
    VariantSettings,
    VSyncClockPolicy,
    combination_key,
)
from nte_gear_optimizer_app.sdl_swap import SDLSwap


def settings(*, available=True):
    changes, events = [], []
    busy = [False]
    state = VariantSettings(
        available,
        changes.append,
        lambda *a, **k: events.append((a, k)),
        lambda: busy[0],
    )
    return state, changes, events, busy


def test_default_and_non_test_build_never_apply_experiments():
    s, changes, events, busy = settings(available=False)
    assert s.snapshot()['combination'] == 'BASELINE'
    assert not any(s.snapshot()['flags'].values())
    assert s.request('vsync_only', True) == 'DISABLED_NON_TEST_BUILD'
    assert not changes and not events
    assert not s.snapshot()['available']


@pytest.mark.parametrize('bad', [1, 0, 'true', None])
def test_flags_require_real_booleans(bad):
    s, changes, events, busy = settings()
    with pytest.raises(ValueError):
        s.request('vsync_only', bad)
    assert not changes and not any(s.flags.values())


def test_unknown_or_incomplete_variants_cannot_silently_change_settings():
    s, changes, events, busy = settings()
    with pytest.raises(ValueError):
        s.request('unknown', True)
    with pytest.raises(ValueError):
        s.request_flags({'vsync_only': True})
    assert not changes


def test_gesture_keeps_original_combination_and_coalesces_pending_requests():
    s, changes, events, busy = settings()
    busy[0] = True
    assert s.request('scissor', True) == 'DEFERRED_GESTURE_ACTIVE'
    assert s.request('flat_surfaces', True) == 'DEFERRED_GESTURE_ACTIVE'
    assert s.snapshot()['combination'] == 'BASELINE' and not changes
    assert s.idle() == 'NO_PENDING_CHANGE'
    busy[0] = False
    assert s.idle() == 'APPLIED'
    assert s.snapshot()['combination'] == 'scissor+flat_surfaces'
    assert len(changes) == 1
    changes[0]['scissor'] = False
    assert s.flags['scissor'] is True
    assert s.reset() == 'APPLIED' and s.snapshot()['combination'] == 'BASELINE'


def test_snapshot_is_a_copy_and_combination_order_is_stable():
    s, changes, events, busy = settings()
    s.request('gpu_finish', True)
    s.request('vsync_only', True)
    a = s.snapshot()
    a['flags']['vsync_only'] = False
    assert s.flags['vsync_only']
    assert (
        combination_key(dict(reversed(list(s.flags.items()))))
        == 'vsync_only+gpu_finish'
    )
    assert tuple(s.flags) == tuple(VARIANT_LABELS)


class Swap:
    def __init__(self, value=1):
        self.value, self.context = value, 123
        self.calls = []
        self.fail_set = False
        self.available = True

    def read(self):
        self.calls.append(('read',))
        return (
            {
                'status': 'READ_CURRENT_CONTEXT',
                'interval': self.value,
                'context': self.context,
            }
            if self.available
            else {'status': 'UNVERIFIED_NO_CURRENT_CONTEXT'}
        )

    def set(self, value):
        self.calls.append(('set', value))
        if self.fail_set:
            return {'status': 'UNVERIFIED_SET_SWAP_FAILED'}
        self.value = value
        return {
            'status': 'SET_AND_READ_CURRENT_CONTEXT',
            'interval': value,
            'context': self.context,
        }


def test_vsync_removes_clock_sleep_only_in_confirmed_gesture_and_restores_idle():
    clock, swap = SimpleNamespace(_max_fps=120.0), Swap()
    policy = VSyncClockPolicy(clock, swap, lambda *a, **k: None)
    policy.configure(True)
    assert clock._max_fps == 120
    before = len(swap.calls)
    policy.begin()
    assert clock._max_fps == 0
    assert len(swap.calls) == before  # no native probe while scrolling
    policy.end()
    assert clock._max_fps == 120
    assert len(swap.calls) == before
    policy.stop()
    assert clock._max_fps == 120


@pytest.mark.parametrize('available,fail_set', [(False, False), (True, True)])
def test_missing_or_unproven_vsync_keeps_clock_limiter(available, fail_set):
    clock, swap = SimpleNamespace(_max_fps=120), Swap(0)
    swap.available, swap.fail_set = available, fail_set
    policy = VSyncClockPolicy(clock, swap, lambda *a, **k: None)
    policy.configure(True)
    policy.begin()
    assert clock._max_fps == 120
    assert policy.snapshot()['status'] == 'UNVERIFIED_VSYNC_UNAVAILABLE'
    policy.end()


def test_vsync_restore_and_context_replacement_use_the_correct_original_interval():
    clock, swap = SimpleNamespace(_max_fps=120), Swap(0)
    policy = VSyncClockPolicy(clock, swap, lambda *a, **k: None)
    policy.configure(True)
    assert swap.value == 1
    policy.configure(False)
    assert swap.value == 0 and policy.snapshot()['restore_status'] == 'RESTORED'
    policy.configure(True)
    policy.suspend()
    swap.context, swap.value = 456, -1
    policy.refresh()
    assert policy.original_swap == -1
    policy.configure(False)
    assert swap.value == -1


def test_clock_configuration_cannot_change_mid_gesture():
    clock, swap = SimpleNamespace(_max_fps=60), Swap()
    policy = VSyncClockPolicy(clock, swap, lambda *a, **k: None)
    policy.configure(True)
    policy.begin()
    with pytest.raises(RuntimeError):
        policy.configure(False)
    with pytest.raises(RuntimeError):
        policy.refresh()
    assert clock._max_fps == 0
    policy.suspend()
    assert clock._max_fps == 60 and not policy.ready


def test_failed_native_restore_is_reported_instead_of_claiming_baseline():
    clock, swap = SimpleNamespace(_max_fps=60), Swap(0)
    events = []
    policy = VSyncClockPolicy(clock, swap, lambda *a, **k: events.append((a, k)))
    policy.configure(True)
    swap.fail_set = True
    policy.configure(False)
    assert clock._max_fps == 60
    assert policy.snapshot()['status'] == 'UNVERIFIED_BASELINE_SWAP_RESTORE'
    assert events and policy.changed_swap


@pytest.mark.parametrize('value', [0, None, float('nan')])
def test_unverifiable_original_clock_limit_is_not_approved(value):
    clock, swap = SimpleNamespace(_max_fps=value), Swap()
    policy = VSyncClockPolicy(clock, swap, lambda *a, **k: None)
    policy.configure(True)
    assert not policy.ready
    assert policy.status == 'UNVERIFIED_BASELINE_CLOCK_LIMIT'
    assert not swap.calls


class Function:
    def __init__(self, fn):
        self.fn = fn

    def __call__(self, *args):
        return self.fn(*args)


class Library:
    def __init__(self):
        self.context, self.interval = 0x100000000123, 0
        self.SDL_GL_GetCurrentContext = Function(lambda: self.context)
        self.SDL_GL_GetSwapInterval = Function(lambda: self.interval)
        self.SDL_GL_SetSwapInterval = Function(self.set_interval)

    def set_interval(self, value):
        self.interval = value
        return 0


def test_sdl_adapter_checks_the_current_context_and_verifies_actual_set_result():
    library = Library()
    swap = SDLSwap('android', loader=lambda name: library)
    assert swap.read()['context'] == 0x100000000123
    assert swap.read()['interval'] == 0
    assert swap.set(1)['status'] == 'SET_AND_READ_CURRENT_CONTEXT'
    assert library.interval == 1
    library.context = None
    assert swap.set(0)['status'] == 'UNVERIFIED_NO_CURRENT_CONTEXT'
    assert library.interval == 1


def test_sdl_adapter_does_not_call_gl_from_another_thread():
    loaded, results = [], []
    swap = SDLSwap('android', loader=lambda name: loaded.append(name))
    thread = threading.Thread(target=lambda: results.append(swap.read()))
    thread.start()
    thread.join()
    assert results == [{'status': 'UNVERIFIED_WRONG_GL_THREAD'}] and not loaded


def test_sdl_library_unavailable_does_not_abort_application_inputs():
    def unavailable(name):
        raise OSError('not installed')

    swap = SDLSwap('android', loader=unavailable)
    assert swap.read()['status'] == 'UNVERIFIED_SDL_UNAVAILABLE'
    assert swap.set(1)['status'] == 'UNVERIFIED_SDL_UNAVAILABLE'


def test_sdl_failed_set_cannot_be_misreported_as_synchronized():
    library = Library()
    library.SDL_GL_SetSwapInterval = Function(lambda value: -1)
    swap = SDLSwap('android', loader=lambda name: library)
    assert swap.set(1)['status'] == 'UNVERIFIED_SET_SWAP_FAILED'
    assert library.interval == 0
    with pytest.raises(ValueError):
        swap.set(True)
