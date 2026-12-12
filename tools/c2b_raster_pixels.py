"""CI-only actual window pixel comparison; no model/input changes."""

import os, sys, json, ctypes
from ctypes import wintypes


def compare_rows(app, scroll, out):
    assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
    if getattr(scroll, 'raster_enabled', None) is False:
        # The failed optimization was withdrawn from production. There is
        # no second rendering path to compare; do not call this pixel PASS.
        assert not scroll.row_caches and not any(scroll.raster_stats().values())
        (out / 'row_native_pixel_comparison.json').write_text(
            json.dumps(
                {
                    'status': 'NOT_APPLICABLE_EXPERIMENT_WITHDRAWN',
                    'active_path': 'ORIGINAL_LIVE_CANVAS',
                    'source': 'PERFORMANCE_FINDINGS_03.json; failed experimental screenshots retained',
                }
            )
            + '\n',
            encoding='utf-8',
            newline='\n',
        )
        return []
    from PIL import ImageGrab, ImageChops
    from kivy.core.window import Window

    api = ctypes.windll.user32
    api.FindWindowW.restype = wintypes.HWND
    handle = api.FindWindowW(None, app.title)
    assert handle
    api.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    api.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
    bounds = wintypes.RECT()
    origin = wintypes.POINT(0, 0)
    assert api.GetWindowRect(handle, ctypes.byref(bounds)) and api.ClientToScreen(
        handle, ctypes.byref(origin)
    )
    # Let the independent scrollbar fade settle before either screenshot.
    # Otherwise its animation can differ even with identical row rendering.
    yield 1.2
    cached = ImageGrab.grab(window=handle).convert('RGB')
    # Pillow's HWND capture here contains the client image (900x700), not
    # GetWindowRect's 916x739 frame. Do not shift row crops by the title bar.
    assert cached.size == tuple(map(round, Window.size)), (cached.size, Window.size)
    vx, vy = scroll.to_window(scroll.x, scroll.y)
    boxes = []
    for _, _, row in scroll.rendered_rows():
        x, y = row.to_window(row.x, row.y)
        if y >= vy and y + row.height <= vy + scroll.height:
            box = (
                round(x),
                round(Window.height - y - row.height),
                round(x + row.width),
                round(Window.height - y),
            )
            boxes.append((row.value, box))
    assert boxes, 'No fully visible inventory row for native pixel comparison'
    assert all(c.stats['failures'] == 0 for c in scroll.row_caches)
    assert all(
        any(
            c.row is row
            and c.frame is not None
            and c.frame.display in c.canvas.children
            for c in scroll.row_caches
        )
        for _, _, row in scroll.rendered_rows()
        if row.opacity > 0
    )
    cached.save(out / 'row_cache_native.png')
    for c in scroll.row_caches:
        c.live()
    yield 0.35
    live = ImageGrab.grab(window=handle).convert('RGB')
    live.save(out / 'row_live_native.png')
    rows = []
    try:
        for identifier, box in boxes:
            diff = ImageChops.difference(cached.crop(box), live.crop(box))
            extrema = diff.getextrema()
            maximum = max(v[1] for v in extrema)
            rows.append(
                {
                    'id': identifier,
                    'box': box,
                    'max_channel_delta': maximum,
                    'tolerance': 2,
                }
            )
        (out / 'row_native_pixel_comparison.json').write_text(
            json.dumps(
                {
                    'scope': 'Actual isolated Windows window; all fully visible inventory rows, cache vs original same widgets/content. Only <=2/255 GPU rounding allowed.',
                    'rows': rows,
                    'status': 'PASS'
                    if all(v['max_channel_delta'] <= 2 for v in rows)
                    else 'FAIL',
                    'failure_deferred_until_after_performance': True,
                },
                indent=2,
            )
            + '\n',
            encoding='utf-8',
            newline='\n',
        )
    finally:
        for c in scroll.row_caches:
            c.invalidate()
    yield 0.35
    # A failure remains a failed native job, but collect causal performance
    # evidence first. No threshold/expectation is relaxed to produce PASS.
    return rows
