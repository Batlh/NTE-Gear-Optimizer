from types import SimpleNamespace

import pytest

from nte_gear_optimizer_app.canvas_variants import (
    CanvasPresence,
    ChildCanvasCull,
    InstructionBatchSwap,
    intersects,
    scissor_rectangle,
    window_rectangle,
)


class BindTexture:
    pass


class Vertex:
    def __init__(self):
        self.binding = BindTexture()


class Canvas:
    def __init__(self, items=()):
        self.children = []
        for item in items:
            self.add(item)

    def add(self, item):
        if isinstance(item, Vertex):
            self.children.append(item.binding)
        self.children.append(item)

    def insert(self, index, item):
        if isinstance(item, Vertex):
            self.children.insert(index, item.binding)
            # Exact pinned Kivy2.3.2 rinsert order, deliberately unlike radd.
        self.children.insert(index, item)

    def remove(self, item):
        self.children.remove(item)
        if isinstance(item, Vertex):
            self.children.remove(item.binding)

    def indexof(self, item):
        return self.children.index(item) if item in self.children else -1


def test_original_texture_binding_and_neighbors_survive_many_roundtrips():
    left, right, original, replacement = object(), object(), Vertex(), object()
    c = Canvas([left, original, right])
    expected = tuple(c.children)
    swap = InstructionBatchSwap(c, [original], replacement)
    for _ in range(25):
        swap.enable()
        assert c.children == [left, replacement, right]
        swap.disable()
        assert tuple(c.children) == expected


def test_original_stencil_batch_restores_bar_instructions_and_implicit_bindings():
    push, rect, use, replacement, bar = object(), Vertex(), object(), object(), Vertex()
    c = Canvas([push, rect, use, bar])
    expected = tuple(c.children)
    swap = InstructionBatchSwap(c, [push, rect, use], replacement)
    swap.enable()
    assert c.children == [replacement, bar.binding, bar]
    swap.disable()
    assert tuple(c.children) == expected


def test_missing_or_interleaved_source_block_is_rejected_before_mutating_canvas():
    a, b, extra = object(), object(), object()
    c = Canvas([a, extra, b])
    expected = tuple(c.children)
    with pytest.raises(ValueError):
        InstructionBatchSwap(c, [a, b], object()).enable()
    with pytest.raises(ValueError):
        InstructionBatchSwap(c, [object()], object()).enable()
    assert tuple(c.children) == expected


def test_new_before_after_groups_survive_while_original_order_is_restored():
    a, b, patch, new_before, new_after = (
        object(),
        object(),
        Vertex(),
        object(),
        object(),
    )
    c = Canvas([a, patch, b])
    swap = InstructionBatchSwap(c, [patch], object())
    swap.enable()
    c.insert(0, new_before)
    c.insert(len(c.children), new_after)
    swap.disable()
    assert c.children == [new_before, a, patch.binding, patch, b, new_after]


def widget(x, y, w, h, transform=lambda x, y: (x, y)):
    return SimpleNamespace(x=x, y=y, width=w, height=h, to_window=transform)


def test_scissor_uses_window_coordinates_and_keeps_partial_edge_pixels():
    w = widget(2.2, 3.4, 10.1, 20.2, lambda x, y: (x + 100, y + 200))
    assert scissor_rectangle(w) == (102, 203, 11, 21)
    assert intersects(window_rectangle(w), (110, 220, 200, 300))
    assert not intersects(window_rectangle(w), (200, 300, 400, 500))


def test_rotated_or_sheared_views_cannot_silently_drop_clipping():
    with pytest.raises(ValueError):
        scissor_rectangle(widget(0, 0, 10, 10, lambda x, y: (x + y, y)))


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


def test_hidden_root_restores_below_new_modals_and_keeps_background_anchor():
    background, root, popup, next_popup = object(), object(), object(), object()
    c = Canvas([background, root, popup])
    presence = CanvasPresence(c, root)
    presence.hide()
    c.remove(popup)
    c.insert(len(c.children), next_popup)
    presence.restore()
    assert c.children == [background, root, next_popup]


def test_root_hidden_twice_and_restored_twice_does_not_duplicate_canvas():
    root = object()
    c = Canvas([root])
    presence = CanvasPresence(c, root)
    presence.hide()
    presence.hide()
    assert not c.children
    presence.restore()
    presence.restore()
    assert c.children == [root]
