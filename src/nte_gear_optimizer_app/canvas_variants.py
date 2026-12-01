"""Small reversible Canvas operations; no Kivy import or model-state writes."""

import math


def reconcile_instructions(canvas, desired):
    desired = tuple(desired)
    for instruction in tuple(canvas.children):
        if instruction not in desired:
            canvas.remove(instruction)
    for index, instruction in enumerate(desired):
        if index < len(canvas.children) and canvas.children[index] is instruction:
            continue
        if instruction in canvas.children:
            canvas.remove(instruction)
        canvas.insert(index, instruction)


def window_rectangle(widget):
    corners = [
        widget.to_window(widget.x + dx, widget.y + dy)
        for dx, dy in (
            (0, 0),
            (widget.width, 0),
            (0, widget.height),
            (widget.width, widget.height),
        )
    ]
    a, b, c, d = corners
    # Only conservative axis-aligned visibility; unknown transforms draw all.
    if not (
        math.isclose(a[1], b[1], abs_tol=0.01)
        and math.isclose(c[1], d[1], abs_tol=0.01)
        and math.isclose(a[0], c[0], abs_tol=0.01)
        and math.isclose(b[0], d[0], abs_tol=0.01)
    ):
        raise ValueError('Rotated/sheared view requires original stencil')
    xs, ys = zip(*corners)
    return min(xs), min(ys), max(xs), max(ys)


def intersects(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


class ChildCanvasCull:
    """Only a plain child-canvas container; never remove widgets or bindings."""

    def __init__(self, body):
        self.body = body
        self.status = 'BASELINE'
        self.hidden = 0

    def all_canvases(self):
        return tuple(w.canvas for w in reversed(self.body.children))

    def update(self, visible):
        all_canvases = self.all_canvases()
        current = tuple(self.body.canvas.children)
        if any(c not in all_canvases for c in current):
            self.restore()
            self.status = 'UNVERIFIED_NON_CHILD_CANVAS'
            return
        if any(c not in all_canvases for c in visible):
            raise ValueError('Visibility set contains a foreign canvas')
        desired = tuple(c for c in all_canvases if c in visible)
        if current != desired:
            reconcile_instructions(self.body.canvas, desired)
        self.hidden = len(all_canvases) - len(desired)
        self.status = 'CULLING_CHILD_CANVASES'

    def restore(self):
        desired = self.all_canvases()
        existing = tuple(self.body.canvas.children)
        extras = [x for x in existing if x not in desired]
        if not extras:
            reconcile_instructions(self.body.canvas, desired)
        else:
            # Unsupported additions remain intact; restore every current child.
            merged = []
            iterator = iter(desired)
            for item in existing:
                merged.append(next(iterator) if item in desired else item)
            merged.extend(iterator)
            reconcile_instructions(self.body.canvas, merged)
        self.hidden = 0
        self.status = 'BASELINE'
