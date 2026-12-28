"""Text-only row sizing; measured once per viewport, never while recycling."""

import math
import re


def wrapped_lines(text, width, measure):
    """Conservative word wrapping using the same font's advance measurements."""
    if width <= 0:
        return 1
    lines = 0
    for paragraph in text.split('\n'):
        count, used = 1, 0
        for token in re.findall(r'\S+|\s+', paragraph):
            advance = measure(token)
            if token.isspace():
                if used:
                    used += advance
                continue
            if used and used + advance > width:
                count += 1
                used = 0
            if advance <= width:
                used += advance
            else:
                # Whole-word division can undercount when a glyph cannot fit
                # in the remainder. Break long names at measured glyph edges.
                for char in token:
                    part = measure(char)
                    if used and used + part > width:
                        count += 1
                        used = 0
                    used += part
        lines += count
    return lines


def row_height(entries, width, measure, line_height, minimum, padding):
    cache = {}

    def cached(text):
        if text not in cache:
            cache[text] = measure(text)
        return cache[text]

    # Include the selected mark so changing selection cannot change geometry.
    lines = max(
        (wrapped_lines('✓  ' + name, width, cached) for name, _ in entries), default=1
    )
    return max(minimum, math.ceil(lines * line_height + padding))
