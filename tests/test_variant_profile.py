from types import SimpleNamespace

import pytest

from nte_gear_optimizer_app.frame_profile import FrameProfiler


class Variants:
    def __init__(self, now):
        self.now, self.ends, self.begins = now, 0, 0

    def draw_before(self):
        pass

    def draw_after(self):
        return None

    def begin_gesture(self):
        self.begins += 1

    def end_gesture(self):
        self.ends += 1

    def gpu_sync(self):
        start = self.now[0]
        self.now[0] += 0.003
        return start, self.now[0]

    def gesture_snapshot(self):
        return {'combination': 'gpu_finish', 'timing_perturbed': True}


def test_gpu_wait_is_separate_from_draw_and_flip_and_counted_only_once():
    now = [0.0]

    def flip():
        now[0] += 0.0002

    window = SimpleNamespace(
        bind=lambda **kw: None, unbind=lambda **kw: None, flip=flip
    )
    p = FrameProfiler(window, lambda: True, lambda: now[0])
    p.variants = Variants(now)
    p.begin()
    p.gesture_started()
    for _ in range(2):
        now[0] += 0.008
        p.before_draw()
        now[0] += 0.001
        p.before_flip()
        window.flip()
    result = p.finish()
    assert result['statistics']['draw_dispatch_ms']['median'] == pytest.approx(1)
    assert result['statistics']['gpu_finish_wall_ms']['median'] == pytest.approx(3)
    assert result['statistics']['flip_call_wall_ms']['median'] == pytest.approx(0.2)
    exclusive = result['attribution']['summary']['exclusive_total_ms']
    assert exclusive['gpu_sync'] == pytest.approx(3)
    assert exclusive['draw'] == pytest.approx(1)
    assert result['render_variants']['combination'] == 'gpu_finish'
    assert p.variants.begins == 1 and p.variants.ends == 1
    assert p.flips_total == 2
    p.stop()


def test_clock_limiter_is_restored_even_when_profile_finish_fails():
    p = FrameProfiler(None, lambda: True)
    p.variants = Variants([0.0])

    def fail():
        raise RuntimeError('profile serialization failure')

    p._finish = fail
    with pytest.raises(RuntimeError):
        p.finish()
    assert p.variants.ends == 1
    p.stop()


def test_actual_flips_are_counted_when_not_profiling_without_forcing_a_draw():
    called = []
    window = SimpleNamespace(
        bind=lambda **kw: None,
        unbind=lambda **kw: None,
        flip=lambda: called.append(True),
    )
    p = FrameProfiler(window, lambda: False)
    assert p.flips_total == 0
    window.flip()
    assert called == [True] and p.flips_total == 1
    assert p.finish()['frames_observed'] == 0
    p.stop()


def test_probe_cpu_cost_is_not_draw_time_and_is_accounted_as_measurement():
    now = [0.0]
    p = FrameProfiler(None, lambda: True, lambda: now[0])
    v = Variants(now)
    v.draw_probe_enabled = True
    v.draw_probe = SimpleNamespace(cards=[])
    v.draw_before = lambda: now.__setitem__(0, now[0] + 0.002)
    v.draw_after = lambda: now.__setitem__(0, now[0] + 0.003)
    p.variants = v
    p.begin()
    p.before_draw()
    now[0] += 0.001
    p.before_flip()  # fallback records the actual frame
    r = p.finish()
    assert r['statistics']['draw_dispatch_ms']['median'] == pytest.approx(1)
    f = r['attribution']['frames'][0]
    categories = r['attribution']['categories']
    assert f['exclusive_ms'][categories.index('measurement')] == pytest.approx(5)
    p.stop()
