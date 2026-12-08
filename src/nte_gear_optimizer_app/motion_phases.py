"""Bounded physics-tick evidence separate from GL flips and physical presentation."""

from .scroll_metrics import frame_statistics


def phase_statistics(samples, released, stopped, refresh_hz):
    result = {}
    windows = {
        'finger_down': (None, released),
        'inertia': (released, stopped),
        'last_200ms': (max(released, stopped - 0.2), stopped),
    }
    for name, (lower, upper) in windows.items():
        rows = [
            r for r in samples if (lower is None or r[0] >= lower) and r[0] <= upper
        ]
        visible_intervals = []
        subpixel = 0
        for before, after in zip(rows, rows[1:]):
            if after[0] <= before[0]:
                continue
            if abs(after[1] - before[1]) < 1:
                subpixel += 1
            else:
                visible_intervals.append((before[0], after[0]))
        # Each pair is independent: never bridge excluded no-motion intervals.
        slots = missed = 0
        durations = []
        for a, b in visible_intervals:
            stat = frame_statistics([a, b], refresh_hz)
            durations.append((b - a) * 1000)
            slots += stat.get('expected_refresh_slots', 0)
            missed += stat.get('missed_refresh_slots', 0)
        result[name] = {
            'physics_samples': len(rows),
            'visible_intervals': len(visible_intervals),
            'subpixel_or_stationary_intervals': subpixel,
            'visible_motion_missed_slots_percent': 100 * missed / slots
            if slots
            else None,
            'visible_interval_max_ms': max(durations) if durations else None,
            'scope': 'Physics callback cadence with displacement >=1 window pixel. Subpixel/stationary intervals are counted separately, not missed images. GL flip proxy remains separate; not display presentation proof.',
        }
    return result
