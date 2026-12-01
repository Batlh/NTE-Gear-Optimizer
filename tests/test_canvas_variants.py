from types import SimpleNamespace
import pytest
from test_variant_runtime import Canvas
from nte_gear_optimizer_app import canvas_variants as graphics
from nte_gear_optimizer_app.canvas_variants import (
    ChildCanvasCull,
    intersects,
    window_rectangle,
)


def test_removed_graphics_replacements_are_not_available():
    for name in ('InstructionBatchSwap', 'CanvasPresence', 'scissor_rectangle'):
        assert not hasattr(graphics, name)


def test_partial_edge_children_remain_visible_and_unknown_transform_is_rejected():
    w = SimpleNamespace(
        x=2.0, y=3.0, width=10.0, height=20.0, to_window=lambda x, y: (x + 100, y + 200)
    )
    assert intersects(window_rectangle(w), (110, 220, 200, 300))
    assert not intersects(window_rectangle(w), (200, 300, 400, 500))
    w.to_window = lambda x, y: (x + y, y)
    with pytest.raises(ValueError):
        window_rectangle(w)


def body():
    widgets = [SimpleNamespace(canvas=object()) for _ in range(4)]
    b = SimpleNamespace(
        children=list(reversed(widgets)), canvas=Canvas([w.canvas for w in widgets])
    )
    return b, widgets


def test_culling_keeps_widget_tree_and_restores_exact_canvas_order():
    b, widgets = body()
    children = tuple(b.children)
    canvases = tuple(b.canvas.children)
    cull = ChildCanvasCull(b)
    cull.update([widgets[1].canvas, widgets[2].canvas])
    assert b.canvas.children == [widgets[1].canvas, widgets[2].canvas]
    assert cull.hidden == 2 and tuple(b.children) == children
    cull.restore()
    assert tuple(b.canvas.children) == canvases and tuple(b.children) == children


def test_removed_hidden_widgets_are_not_resurrected_and_new_children_are_kept():
    b, widgets = body()
    cull = ChildCanvasCull(b)
    cull.update([widgets[1].canvas])
    b.children.remove(widgets[0])
    extra = SimpleNamespace(canvas=object())
    b.children.insert(0, extra)
    b.canvas.insert(len(b.canvas.children), extra.canvas)
    cull.update([extra.canvas])
    cull.restore()
    assert widgets[0].canvas not in b.canvas.children
    assert b.canvas.children == [w.canvas for w in reversed(b.children)]


def test_unknown_container_instructions_disable_culling_without_deleting_them():
    b, widgets = body()
    cull = ChildCanvasCull(b)
    cull.update([widgets[1].canvas])
    unknown = object()
    b.canvas.insert(0, unknown)
    cull.update([widgets[1].canvas])
    assert cull.status == 'UNVERIFIED_NON_CHILD_CANVAS'
    assert unknown in b.canvas.children
    assert all(w.canvas in b.canvas.children for w in widgets)


def test_foreign_canvas_is_rejected_and_does_not_change_supported_container():
    b, widgets = body()
    cull = ChildCanvasCull(b)
    before = tuple(b.canvas.children)
    with pytest.raises(ValueError):
        cull.update([object()])
    assert tuple(b.canvas.children) == before
