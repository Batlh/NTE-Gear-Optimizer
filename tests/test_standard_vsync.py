"""Standard scheduling in normal builds; no local Kivy app is started."""

from types import SimpleNamespace
import pytest
from test_variant_runtime import runtime
from nte_gear_optimizer_app.frame_profile import FrameProfiler


def test_normal_build_prepares_vsync_before_first_contact_and_keeps_idle_limit():
    r, clock, swap, now, events = runtime(False)
    assert r.policy.ready and r.policy.enabled
    assert clock._max_fps == 120
    calls = swap.calls
    r.note_touch()
    r.begin_gesture()
    assert clock._max_fps == 0 and swap.calls == calls
    assert r.start_snapshot()['preparation']['reason'] == 'startup'
    r.end_gesture()
    assert clock._max_fps == 120 and swap.calls == calls
    r.stop()


def test_normal_build_gpu_diagnostic_stays_unavailable():
    calls = []
    r, clock, swap, now, events = runtime(False, gpu=lambda: calls.append(1))
    assert r.settings.request('gpu_finish', True) == 'DISABLED_NON_TEST_BUILD'
    assert r.gpu_sync() is None and not calls
    r.begin_gesture()
    assert clock._max_fps == 0
    r.suspend()
    assert clock._max_fps == 120 and not r.policy.ready
    r.stop()


def test_unproven_context_keeps_original_limiter_without_blocking_inputs():
    r, clock, swap, now, events = runtime(False)
    swap.read = lambda: {'status': 'UNVERIFIED_NO_CURRENT_CONTEXT'}
    r.suspend()
    r.note_touch()
    assert not r.policy.ready
    r.begin_gesture()
    assert clock._max_fps == 120
    r.end_gesture()
    r.stop()


def test_resume_callback_during_gesture_defers_native_query_and_preserves_clock():
    r, clock, swap, now, events = runtime(False)
    r.suspend()
    r.resume()
    callback = clock.events[-1]
    r.note_touch()
    r.begin_gesture()
    calls = swap.calls
    callback.fn(0)
    assert swap.calls == calls and clock._max_fps == 0
    assert r.resume_preparation_pending
    r.end_gesture()
    r.idle()
    assert swap.calls == calls + 1 and clock._max_fps == 120
    r.stop()


def test_first10_frames_survive_raw_tail_and_first_gesture_survives_recent_ring():
    now = [0.0]
    window = SimpleNamespace(
        bind=lambda **kw: None, unbind=lambda **kw: None, flip=lambda: None
    )
    p = FrameProfiler(window, lambda: True, lambda: now[0])
    for gesture in range(12):
        p.begin()
        p.gesture_started()
        for index in range(1300 if gesture == 0 else 12):
            now[0] += 0.008
            p.before_draw()
            now[0] += 0.001
            p.before_flip()
            window.flip()
        result = p.finish()
        head = result['gesture_start_first10']
        assert len(head['frames']) == 10
        assert [x['frame'] for x in head['frames']] == list(range(1, 11))
        assert head['frames'][0]['interval_from_slop_or_previous_ms'] == pytest.approx(
            9
        )
        assert head['frames'][-1]['elapsed_from_slop_ms'] == pytest.approx(90)
    saved = p.start_profile_snapshot()
    assert saved['first']['gesture'] == 1
    assert len(saved['recent']) == 8
    assert saved['recent'][0]['gesture'] == 5
    p.stop()
