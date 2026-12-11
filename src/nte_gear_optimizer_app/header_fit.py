"""Fit full legal header text at layout time, without shortening."""


def fit_font(width, maximum, measure):
    if width <= 0:
        return maximum
    size = maximum
    # Bounded by font size, not text length; no frame-time polling.
    while size > 1 and measure(size) > width:
        size = max(1, size - 0.5)
    return size
