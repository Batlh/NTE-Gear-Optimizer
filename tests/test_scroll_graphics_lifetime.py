from types import SimpleNamespace
import gc
import weakref

from nte_gear_optimizer_app.variant_graphics import ScrollGraphics


class Scroll:
    def __init__(self):
        self.canvas = SimpleNamespace(
            before=SimpleNamespace(children=[object()]),
            after=SimpleNamespace(children=[object(), object()]),
        )


def adapter(scroll):
    value = object.__new__(ScrollGraphics)
    value.scroll_ref = weakref.ref(scroll)
    value.label = 'finished_selector'
    value.cull_enabled = True
    value.status = 'ALREADY_RECYCLED_BOUNDED'
    value.recycled = True
    value.culler = None
    value.original_before = tuple(scroll.canvas.before.children)
    value.original_after = tuple(scroll.canvas.after.children)
    return value


def test_collected_scroll_has_no_canvas_snapshot_or_app_crash():
    scroll = Scroll()
    value = adapter(scroll)
    del scroll
    gc.collect()
    assert value.scroll_ref() is None
    assert value.snapshot() is None


def test_live_scroll_keeps_exact_existing_stencil_diagnostics():
    scroll = Scroll()
    value = adapter(scroll)
    assert value.snapshot() == {
        'scroll': 'finished_selector',
        'cull_requested': True,
        'status': 'ALREADY_RECYCLED_BOUNDED',
        'hidden_child_canvases': 0,
        'recycled': True,
        'canvas_before': ['object'],
        'canvas_after': ['object', 'object'],
        'original_stencil_preserved': True,
    }
    scroll.canvas.before.children.append(object())
    assert value.snapshot()['original_stencil_preserved'] is False


def test_snapshot_holds_one_strong_reference_during_canvas_reads():
    scroll = Scroll()
    value = adapter(scroll)
    reads = []

    def one_read():
        reads.append(True)
        return scroll if len(reads) == 1 else None

    value.scroll_ref = one_read
    assert value.snapshot()['original_stencil_preserved'] is True
    assert len(reads) == 1
