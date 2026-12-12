"""Exercise live-canvas safety and target reuse with a deterministic graphics adapter."""

from types import SimpleNamespace
from nte_gear_optimizer_app.row_raster_cache import RowRasterCache


class Canvas:
    def __init__(self, *children):
        self.children = list(children)

    def remove(self, item):
        self.children.remove(item)

    def insert(self, index, item):
        self.children.insert(index, item)


class Event:
    def __init__(self, cb):
        self.cb = cb
        self.pending = False

    def __call__(self):
        self.pending = True

    def cancel(self):
        self.pending = False

    def fire(self):
        self.pending = False
        self.cb()


class Backend:
    fail = False

    def size(self, row):
        return tuple(row.size)

    def allocate(self, row, reload):
        return SimpleNamespace(size=self.size(row), display=object())

    def render(self, frame, source, row):
        if self.fail:
            raise ValueError('simulated GPU fault')
        frame.rendered_text = row.text

    def geometry(self, frame, row):
        frame.pos = row.pos


def prepare():
    source = object()
    a = object()
    b = object()
    canvas = Canvas(a, source, b)
    row = SimpleNamespace(
        parent=SimpleNamespace(canvas=canvas),
        canvas=source,
        size=(200, 88),
        pos=(0, 0),
        text='A',
        opacity=1,
        bind=lambda **kw: None,
        unbind=lambda **kw: None,
    )
    cache = RowRasterCache(row, Event, Backend())
    return row, cache, canvas, a, b


def test_rebinding_never_shows_old_bitmap_for_new_id():
    row, c, canvas, a, b = prepare()
    c.trigger.fire()
    assert canvas.children == [a, c.frame.display, b] and c.frame.rendered_text == 'A'
    row.text = 'B'
    c.invalidate()
    assert canvas.children == [a, row.canvas, b]  # live B immediately, never bitmap A
    c.trigger.fire()
    assert c.frame.rendered_text == 'B' and c.stats['allocations'] == 1


def test_position_motion_reuses_target_without_capture_or_layout():
    row, c, canvas, a, b = prepare()
    c.trigger.fire()
    for y in range(100):
        row.pos = (0, y)
        c.moved()
    assert (
        c.stats['captures'] == 1
        and c.stats['allocations'] == 1
        and c.frame.pos == (0, 99)
    )


def test_gpu_failure_restores_exact_live_order_without_retry_loop():
    row, c, canvas, a, b = prepare()
    c.backend.fail = True
    c.trigger.fire()
    assert canvas.children == [a, row.canvas, b] and c.stats['failures'] == 1
    assert not c.trigger.pending


def test_close_restores_source_canvas_and_cancels_pending_capture():
    row, c, canvas, a, b = prepare()
    c.trigger.fire()
    c.close()
    assert canvas.children == [a, row.canvas, b] and not c.trigger.pending
    c.invalidate()
    assert not c.trigger.pending


def test_resize_gets_new_target_while_ordinary_rebind_reuses_one():
    row, c, *_ = prepare()
    c.trigger.fire()
    row.size = (300, 88)
    c.invalidate()
    c.trigger.fire()
    assert c.stats['allocations'] == 2 and c.frame.size == (300, 88)


def test_inactive_pool_slot_preallocates_target_before_its_first_scroll_use():
    row, c, *_ = prepare()
    row.opacity = 0
    c.trigger.fire()
    assert (
        c.frame is not None and c.stats['allocations'] == 1 and c.stats['captures'] == 0
    )
    assert not c.trigger.pending
    row.opacity = 1
    c.opacity()
    c.trigger.fire()
    assert c.stats['allocations'] == 1 and c.stats['captures'] == 1
