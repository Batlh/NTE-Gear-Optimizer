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


def test_compact_buffer_has_explicit_eviction_and_no_raw_frames_or_widget_state():
    from nte_gear_optimizer_app.variant_summary import VariantSummaryBuffer

    buffer = VariantSummaryBuffer(2)
    for i in range(3):
        value = row()
        value['frame_profile'] = {
            'rows': [['huge']],
            'inventory': {'widget': 'state'},
            'attribution': {'frames': [['raw']], 'summary': {'complete_intervals': 1}},
        }
        buffer.append(value)
    assert buffer.metadata()['total_gestures'] == 3
    assert buffer.metadata()['retained_gestures'] == 2
    assert buffer.metadata()['evicted_gestures'] == 1
    assert buffer.groups()[0]['gesture_count'] == 2
    assert all(
        'rows' not in r['frame_profile']
        and 'inventory' not in r['frame_profile']
        and 'frames' not in r['frame_profile']['attribution']
        for r in buffer.rows
    )


def test_compact_buffer_owns_summaries_after_original_profile_is_trimmed_or_mutated():
    from nte_gear_optimizer_app.variant_summary import VariantSummaryBuffer

    buffer = VariantSummaryBuffer()
    value = row()
    value['frame_profile'] = {
        'attribution': {
            'summary': {
                'complete_intervals': 2,
                'exclusive_total_ms': {'draw': 4},
                'unassigned_ms': {'sum': 2},
            }
        }
    }
    buffer.append(value)
    value['frame_profile']['attribution']['summary']['exclusive_total_ms']['draw'] = 999
    value['frame_profile'].clear()
    assert buffer.groups()[0]['cpu_mean_exclusive_ms']['draw'] == 2


def test_full_capacity_warning_is_visible_before_first_eviction_and_stays_after():
    from nte_gear_optimizer_app.variant_summary import VariantSummaryBuffer

    b = VariantSummaryBuffer()
    for _ in range(255):
        b.append(row())
    assert not b.warning() and b.metadata()['evicted_gestures'] == 0
    b.append(row())
    text = (
        'Speicher voll – bitte jetzt exportieren, ältere Messungen werden überschrieben'
    )
    assert b.warning() == text and b.metadata()['visible_warning'] == text
    assert b.metadata()['evicted_gestures'] == 0
    b.append(row())
    assert b.warning() == text and b.metadata()['evicted_gestures'] == 1
    assert len(b.rows) == 256


def test_result_culling_ab_is_not_mixed_in_compact_buffer():
    from nte_gear_optimizer_app.variant_summary import VariantSummaryBuffer

    b = VariantSummaryBuffer()
    for mode, value in [(True, 1), (False, 50), (True, 3)]:
        r = row(missed=value)
        r['render_variants']['result_cull_override'] = mode
        b.append(r)
    groups = {r['result_cull_override']: r for r in b.groups()}
    assert groups[True]['missed_frames_median_percent'] == 2
    assert groups[False]['missed_frames_median_percent'] == 50


def test_compact_buffer_preserves_observation_groups():
    from nte_gear_optimizer_app.variant_summary import (
        VariantSummaryBuffer,
        summarize_by_variant,
    )

    buffer = VariantSummaryBuffer()
    for flag, loss in [(False, 1), (True, 20)]:
        buffer.append(
            {
                'status': 'MEASURED_GL_FLIP_PROXY',
                'scroll': 'step4',
                'refresh_hz': 120,
                'fps': 120,
                'missed_frames_percent': loss,
                'render_variants': {
                    'combination': 'STANDARD',
                    'draw_probe_enabled': flag,
                },
            }
        )
    groups = summarize_by_variant(list(buffer.rows))
    assert len(groups) == 2
    assert {
        r['draw_probe_enabled']: r['missed_frames_median_percent'] for r in groups
    } == {False: 1, True: 20}


def test_legacy_observation_fallback_does_not_override_explicit_current_off():
    from nte_gear_optimizer_app.variant_summary import observation_enabled

    assert (
        observation_enabled(
            {'draw_probe_enabled': None, 'result_draw_observation': True}
        )
        is True
    )
    assert (
        observation_enabled(
            {'draw_probe_enabled': False, 'result_draw_observation': True}
        )
        is False
    )
    assert observation_enabled({}) is None
