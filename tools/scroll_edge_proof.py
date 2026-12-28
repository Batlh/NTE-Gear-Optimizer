"""Conservative pixel-bound proof for native integer-coordinate scroll endpoints.

Before the first observed content-position sample, manual scroll displacement
cannot exceed the touch's maximum distance from its origin. Subsequent absolute
content displacements are accumulated by ScrollMetrics.changed(). One extra
pixel covers coordinate rounding and 0.002 covers the two 3-decimal trace fields.
With stable layout, extent * abs(delta(scroll_y)) <= that sum.
No display rate is inferred from this bound.
"""

import math


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def extend_bound(previous, before, after, distance, touch_max, *, layout_calls=0):
    if not all(number(v) for v in (before, after, distance, touch_max)):
        return previous
    delta = abs(after - before)
    if delta == 0 or distance < 0 or touch_max <= 0 or layout_calls != 0:
        return previous
    upper = (distance + touch_max + 1.002) / delta
    return min(previous, upper) if previous is not None else upper


def native_pixel_edge(position, target, extent_upper, measured, native):
    if position == target:
        return {'status': 'EXACT_EDGE', 'normalized_position': position}
    if (
        native is not True
        or type(measured) is not int
        or measured <= 0
        or target not in (0, 1)
    ):
        return None
    if not number(position) or not number(extent_upper) or extent_upper <= 0:
        return None
    remaining_upper = (
        abs(position - target) + math.ulp(position) + math.ulp(float(target))
    ) * extent_upper
    remaining_upper += 2 * math.ulp(remaining_upper)
    if remaining_upper >= 0.5:
        return None
    return {
        'status': 'PROVEN_NATIVE_HALF_PIXEL_EDGE',
        'normalized_position': position,
        'normalized_target': target,
        'extent_upper_window_px': extent_upper,
        'remaining_upper_window_px': remaining_upper,
        'scope': 'Native integer-coordinate rounding edge; no edge FPS or physical presentation claim.',
    }
