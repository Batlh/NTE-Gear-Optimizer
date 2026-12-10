from nte_gear_optimizer_app.frame_profile import FrameProfiler
from types import SimpleNamespace


def test_buffer_is_bounded_and_has_cpu_spans_not_exclusive_sum():
    now = [0.0]

    def actual_flip():
        now[0] += 0.0002

    window = SimpleNamespace(
        bind=lambda **kw: None, unbind=lambda **kw: None, flip=actual_flip
    )
    p = FrameProfiler(window, lambda: True, lambda: now[0])
    p.begin()
    for _ in range(1300):
        p.add('layout', 0.1)
        p.add('keyboard_probe', 2)
        now[0] += 0.008
        p.before_draw()
        now[0] += 0.001
        p.before_flip()
        window.flip()
    v = p.finish()
    assert (
        v['frames_observed'] == 1300 and len(v['rows']) == 1200 and v['raw_truncated']
    )
    assert v['statistics']['keyboard_probe_ms']['median'] == 2
    assert v['statistics']['layout_calls']['median'] == 1
    assert 'Inclusive/nested' in v['scope']
    assert p.finish()['rows'] == []
    p.stop()


def test_disabled_profile_does_not_record_or_force_frames():
    p = FrameProfiler(None, lambda: True)
    p.enabled = False
    assert not p.recording()
    p.before_draw()
    p.before_flip()
    assert p.finish()['frames_observed'] == 0
    p.stop()


def test_first_gesture_is_per_page_entry_and_modals_do_not_consume_it():
    now = [0.0]
    p = FrameProfiler(None, lambda: True, lambda: now[0])
    p.enter_page('step4')
    for label, expected in [('debug', None), ('step4', True), ('step4', False)]:
        p.begin()
        p.gesture_started()
        p.note_view(label)
        result = p.finish()
        assert (
            result['page_entry']['first_after_entry'] if result['page_entry'] else None
        ) is expected
    p.enter_page('step3')
    p.enter_page('step4')
    p.begin()
    p.gesture_started()
    p.note_view('step4')
    assert p.finish()['page_entry']['first_after_entry']
    p.stop()


def test_draw_spikes_survive_raw_tail_eviction_with_explicit_overflow():
    now = [0.0]
    p = FrameProfiler(None, lambda: True, lambda: now[0])
    p.begin()
    p.gesture_started()
    p.note_view('step4')
    for _ in range(70):
        p.before_draw()
        now[0] += 0.02
        p.before_flip()
    for _ in range(1300):
        now[0] += 0.008
        p.draw_ms = 0
        p.record(None)
    r = p.finish()
    assert r['draw_spikes_total'] == 70
    assert len(r['draw_spikes']) == 64 and r['draw_spikes_truncated']
    assert r['draw_spikes'][0]['frame'] == 7
    assert r['draw_spikes'][0]['elapsed_from_slop_ms'] is not None
    p.stop()


def test_disabled_card_observation_skips_the_entire_per_frame_probe_path():
    from types import SimpleNamespace
    from nte_gear_optimizer_app.frame_profile import FrameProfiler

    calls = []
    profiler = FrameProfiler(None, lambda: True)
    profiler.hook_status = 'ACTUAL_WINDOW_FLIP_CALL'
    profiler.variants = SimpleNamespace(
        draw_probe_enabled=False,
        draw_probe=object(),
        draw_before=lambda: calls.append('before'),
        draw_after=lambda: calls.append('after'),
    )
    profiler.before_draw()
    profiler.before_flip()
    assert calls == [] and not profiler.draw_observer_active
    assert profiler.draw_ms >= 0
    profiler.variants.draw_probe_enabled = True
    profiler.before_draw()
    profiler.before_flip()
    assert calls == ['before', 'after'] and profiler.draw_observer_active
