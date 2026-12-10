"""Bounded per-combination/view/refresh summaries; no device success inference."""

from collections import deque
from copy import deepcopy
import math
import statistics


def finite(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def percentile(values, proportion):
    values = sorted(v for v in values if finite(v))
    return values[max(0, math.ceil(len(values) * proportion) - 1)] if values else None


def observation_enabled(state):
    value = state.get('draw_probe_enabled')
    return value if type(value) is bool else state.get('result_draw_observation')


def summarize_by_variant(rows):
    groups = {}
    for row in rows:
        state = row.get('render_variants') or {}
        combo = state.get('combination') or row.get('variant_combination') or 'BASELINE'
        hz = row.get('refresh_hz')
        hz = hz if finite(hz) and hz > 1 else None
        key = (
            combo,
            row.get('scroll'),
            hz,
            state.get('result_cull_override'),
            observation_enabled(state),
        )
        groups.setdefault(key, []).append(row)
    results = []
    for (combo, area, hz, result_cull, observation), members in groups.items():
        fps = [r['fps'] for r in members if finite(r.get('fps'))]
        missed = [
            r['missed_frames_percent']
            for r in members
            if r.get('status') == 'MEASURED_GL_FLIP_PROXY'
            and hz is not None
            and finite(r.get('missed_frames_percent'))
        ]
        p95 = [
            r['frame_interval_p95_ms']
            for r in members
            if finite(r.get('frame_interval_p95_ms'))
        ]
        frames = 0
        times = {}
        unassigned = 0.0
        gpu_sum = 0.0
        gpu_n = 0
        truncated = 0
        overflow = 0
        for row in members:
            profile = row.get('frame_profile') or {}
            summary = profile.get('attribution', {}).get('summary', {})
            count = summary.get('complete_intervals', 0)
            if isinstance(count, int) and count > 0:
                frames += count
                for category, value in summary.get('exclusive_total_ms', {}).items():
                    if finite(value):
                        times[category] = times.get(category, 0.0) + value
                unassigned += (summary.get('unassigned_ms') or {}).get('sum', 0)
            gpu = (profile.get('gpu_finish') or {}).get('statistics_ms') or {}
            if gpu.get('n') and finite(gpu.get('sum')):
                gpu_n += gpu['n']
                gpu_sum += gpu['sum']
            truncated += bool(profile.get('raw_truncated'))
            overflow += summary.get('overflow', 0)
        results.append(
            {
                'combination': combo,
                'result_cull_override': result_cull,
                'draw_probe_enabled': observation,
                'scroll': area,
                'refresh_hz': hz,
                'gesture_count': len(members),
                'measured_gestures': len(fps),
                'stable_refresh_gestures': len(missed),
                'median_gesture_fps': statistics.median(fps) if fps else None,
                'missed_frames_median_percent': statistics.median(missed)
                if missed
                else None,
                'missed_frames_p90_percent': percentile(missed, 0.9),
                'frame_interval_p95_median_ms': statistics.median(p95) if p95 else None,
                'frame_interval_p95_max_ms': max(p95) if p95 else None,
                'p95_scope': 'Median and maximum of individual gesture p95 values; not a pooled percentile.',
                'cpu_mean_exclusive_ms': {
                    k: round(v / frames, 4) for k, v in times.items()
                }
                if frames
                else {},
                'cpu_unassigned_mean_ms': round(unassigned / frames, 4)
                if frames
                else None,
                'cpu_profile_intervals': frames,
                'truncated_cpu_gestures': truncated,
                'attribution_overflow': overflow,
                'gpu_finish_wall_mean_ms': gpu_sum / gpu_n if gpu_n else None,
                'gpu_finish_samples': gpu_n,
                'timing_perturbed': any(
                    (r.get('render_variants') or {}).get('timing_perturbed')
                    for r in members
                ),
                'scope': 'Retained gestures only. GL flip proxy, no Samsung performance verdict. CPU means use retained complete intervals, not a sum of overlapping spans.',
            }
        )
    return sorted(
        results,
        key=lambda x: (x['combination'], x['scroll'] or '', x['refresh_hz'] or 0),
    )


class VariantSummaryBuffer:
    """Keep compact session comparisons independently of the raw-detail ring."""

    def __init__(self, capacity=256):
        self.rows = deque(maxlen=capacity)
        self.total = 0

    def append(self, row):
        profile = row.get('frame_profile') or {}
        state = row.get('render_variants') or {}
        compact = {
            key: row.get(key)
            for key in (
                'status',
                'scroll',
                'refresh_hz',
                'fps',
                'missed_frames_percent',
                'frame_interval_p95_ms',
                'variant_combination',
            )
        }
        compact['render_variants'] = {
            key: state.get(key)
            for key in (
                'combination',
                'timing_perturbed',
                'result_cull_override',
                'draw_probe_enabled',
                'result_draw_observation',
            )
        }
        compact['frame_profile'] = deepcopy(
            {
                'attribution': {
                    'summary': profile.get('attribution', {}).get('summary', {})
                },
                'gpu_finish': {
                    'statistics_ms': (profile.get('gpu_finish') or {}).get(
                        'statistics_ms'
                    )
                },
                'raw_truncated': profile.get('raw_truncated', False),
            }
        )
        self.rows.append(compact)
        self.total += 1

    def warning(self):
        if len(self.rows) >= self.rows.maxlen:
            return 'Speicher voll – bitte jetzt exportieren, ältere Messungen werden überschrieben'
        return ''

    def metadata(self):
        return {
            'capacity': self.rows.maxlen,
            'visible_warning': self.warning(),
            'total_gestures': self.total,
            'retained_gestures': len(self.rows),
            'evicted_gestures': self.total - len(self.rows),
            'scope': 'Latest256 compact gesture summaries;100 detail records/5raw profiles are separate. Any summary eviction is explicit; no unbounded per-frame storage.',
        }

    def groups(self):
        return summarize_by_variant(self.rows)
