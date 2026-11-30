import pytest

from nte_gear_optimizer_app.variant_summary import summarize_by_variant


def row(missed=0, fps=120, p95=8, combo='BASELINE', area='step2', hz=120):
    return {
        'status': 'MEASURED_GL_FLIP_PROXY',
        'scroll': area,
        'refresh_hz': hz,
        'fps': fps,
        'missed_frames_percent': missed,
        'frame_interval_p95_ms': p95,
        'render_variants': {
            'combination': combo,
            'timing_perturbed': combo == 'gpu_finish',
        },
    }


def test_summary_reports_actual_per_gesture_statistics_without_pooling_p95():
    result = summarize_by_variant([row(0, 120, 8), row(10, 100, 12), row(20, 110, 10)])[
        0
    ]
    assert result['median_gesture_fps'] == 110
    assert result['missed_frames_median_percent'] == 10
    assert result['missed_frames_p90_percent'] == 20
    assert result['frame_interval_p95_median_ms'] == 10
    assert result['frame_interval_p95_max_ms'] == 12
    assert 'not a pooled percentile' in result['p95_scope']


def test_different_combinations_views_and_refresh_modes_are_not_mixed():
    result = summarize_by_variant(
        [row(), row(combo='scissor'), row(area='selector:Ark'), row(hz=60)]
    )
    assert len(result) == 4
    assert all(r['gesture_count'] == 1 for r in result)


def test_missing_or_changed_refresh_cannot_claim_zero_missed_frames():
    unknown, changed = row(hz=None), row()
    changed['status'] = 'UNVERIFIED_REFRESH_CHANGED'
    for result in summarize_by_variant([unknown, changed]):
        assert result['missed_frames_median_percent'] is None
        assert result['stable_refresh_gestures'] == 0


def test_time_breakdown_is_frame_weighted_and_uses_exclusive_intervals():
    a, b = row(combo='gpu_finish'), row(combo='gpu_finish')
    a['frame_profile'] = {
        'attribution': {
            'summary': {
                'complete_intervals': 10,
                'exclusive_total_ms': {'clock_idle': 10},
                'unassigned_ms': {'sum': 5},
            }
        },
        'gpu_finish': {'statistics_ms': {'n': 2, 'sum': 2}},
    }
    b['frame_profile'] = {
        'attribution': {
            'summary': {
                'complete_intervals': 30,
                'exclusive_total_ms': {'clock_idle': 90},
                'unassigned_ms': {'sum': 15},
            }
        },
        'gpu_finish': {'statistics_ms': {'n': 6, 'sum': 30}},
        'raw_truncated': True,
    }
    result = summarize_by_variant([a, b])[0]
    assert result['cpu_profile_intervals'] == 40
    assert result['cpu_mean_exclusive_ms']['clock_idle'] == pytest.approx(2.5)
    assert result['cpu_unassigned_mean_ms'] == pytest.approx(0.5)
    assert result['gpu_finish_wall_mean_ms'] == pytest.approx(4)
    assert result['gpu_finish_samples'] == 8
    assert result['timing_perturbed'] and result['truncated_cpu_gestures'] == 1


def test_non_finite_metrics_do_not_produce_a_fake_performance_result():
    result = summarize_by_variant(
        [row(float('nan'), float('inf'), float('nan'), hz=float('nan'))]
    )[0]
    assert result['median_gesture_fps'] is None
    assert result['missed_frames_p90_percent'] is None
    assert result['frame_interval_p95_max_ms'] is None
