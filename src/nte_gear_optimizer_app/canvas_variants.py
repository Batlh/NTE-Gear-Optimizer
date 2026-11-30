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


class InstructionBatchSwap:
    """Keep the actual original objects, including implicit texture bindings."""

    def __init__(self, canvas, originals, replacement):
        self.canvas, self.originals, self.replacement = (
            canvas,
            tuple(originals),
            replacement,
        )
        self.enabled = False
        self.sequence = None
        self.right_anchors = ()
        self.bindings = {}

    def enable(self):
        if self.enabled:
            return
        sequence = tuple(self.canvas.children)
        if any(x not in sequence for x in self.originals):
            raise ValueError('Pinned original graphics instructions missing')
        positions = [sequence.index(x) for x in self.originals]
        if positions != sorted(positions):
            raise ValueError('Pinned graphics order changed')
        region = sequence[positions[0] : positions[-1] + 1]
        if any(
            x not in self.originals and type(x).__name__ != 'BindTexture'
            for x in region
        ):
            raise ValueError('Unknown instruction inside pinned graphics block')
        self.sequence = sequence
        self.right_anchors = sequence[positions[-1] + 1 :]
        self.bindings = {
            instruction: sequence[index - 1]
            for instruction, index in zip(self.originals, positions)
            if index > 0 and type(sequence[index - 1]).__name__ == 'BindTexture'
        }
        for instruction in self.originals:
            self.canvas.remove(instruction)
        # A VertexInstruction removes its implicit preceding BindTexture too.
        index = 0
        while (
            index < len(sequence)
            and index < len(self.canvas.children)
            and sequence[index] is self.canvas.children[index]
        ):
            index += 1
        self.canvas.insert(index, self.replacement)
        self.enabled = True

    def disable(self):
        if not self.enabled:
            return
        index = self.canvas.indexof(self.replacement)
        if index < 0:
            raise ValueError('Replacement graphics block was removed externally')
        self.canvas.remove(self.replacement)
        index = next(
            (
                self.canvas.indexof(x)
                for x in self.right_anchors
                if x in self.canvas.children
            ),
            min(index, len(self.canvas.children)),
        )
        for instruction in self.originals:
            self.canvas.insert(index, instruction)
            binding = self.bindings.get(instruction)
            if binding is not None:
                # Pinned Kivy2.3.2 VertexInstruction.rinsert puts the vertex
                # before its implicit binding (unlike radd). Restore the
                # original binding-first order using public Canvas methods.
                self.canvas.remove(binding)
                self.canvas.insert(index, binding)
            index = self.canvas.indexof(instruction) + 1
        # New before/after groups are allowed; every original must retain order.
        restored = tuple(x for x in self.canvas.children if x in self.sequence)
        if restored != self.sequence:
            raise ValueError('Original graphics instruction order not restored')
        self.enabled = False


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
    # Scissor is valid for axis-aligned ordinary views, not arbitrary rotation.
    if not (
        math.isclose(a[1], b[1], abs_tol=0.01)
        and math.isclose(c[1], d[1], abs_tol=0.01)
        and math.isclose(a[0], c[0], abs_tol=0.01)
        and math.isclose(b[0], d[0], abs_tol=0.01)
    ):
        raise ValueError('Rotated/sheared view requires original stencil')
    xs, ys = zip(*corners)
    return min(xs), min(ys), max(xs), max(ys)


def scissor_rectangle(widget):
    left, bottom, right, top = window_rectangle(widget)
    x, y = math.floor(left), math.floor(bottom)
    return x, y, max(0, math.ceil(right) - x), max(0, math.ceil(top) - y)


def intersects(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


class CanvasPresence:
    """Hide a root under an opaque modal; independent modal lifetimes may change."""

    def __init__(self, parent_canvas, child_canvas):
        self.parent, self.child = parent_canvas, child_canvas
        self.hidden = False
        self.left_anchors = ()

    def hide(self):
        if self.hidden:
            return
        sequence = tuple(self.parent.children)
        if self.child not in sequence:
            return
        self.left_anchors = sequence[: sequence.index(self.child)]
        self.parent.remove(self.child)
        self.hidden = True

    def restore(self):
        if not self.hidden:
            return
        if self.child not in self.parent.children:
            left = [x for x in self.left_anchors if x in self.parent.children]
            index = self.parent.indexof(left[-1]) + 1 if left else 0
            self.parent.insert(index, self.child)
        self.hidden = False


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
