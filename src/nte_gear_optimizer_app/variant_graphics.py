"""Kivy adapters loaded only by the UI. No model values or touch dispatch edits."""

import weakref

from .canvas_variants import (
    ChildCanvasCull,
    InstructionBatchSwap,
    intersects,
    scissor_rectangle,
    window_rectangle,
)

_runtime = None


def activate_runtime(runtime):
    global _runtime
    _runtime = (
        weakref.ref(runtime) if runtime is not None and runtime.available else None
    )


def register_surface(widget, kind):
    runtime = _runtime() if _runtime is not None else None
    if runtime is None or not runtime.available:
        return
    runtime.register_surface(widget, kind)


class FlatSurface:
    def __init__(self, runtime, widget, kind):
        self.runtime_ref, self.widget_ref = weakref.ref(runtime), weakref.ref(widget)
        self.kind, self.enabled, self.swap = kind, False, None
        self.color = self.rect = self.border_color = self.edge = None
        widget.bind(pos=self.update, size=self.update, disabled=self.update)
        if kind == 'button':
            widget.bind(role=self.update, state=self.update)
        else:
            widget.bind(focus=self.update)

    def create(self):
        from kivy.graphics import Color, InstructionGroup, Line, Rectangle
        from kivy.metrics import dp

        widget = self.widget_ref()
        if widget is None:
            return
        canvas = widget.canvas if self.kind == 'button' else widget.canvas.before
        patches = [x for x in canvas.children if type(x).__name__ == 'BorderImage']
        if len(patches) != 1:
            raise ValueError('Pinned control background changed')
        group = InstructionGroup(noadd=True)
        self.color = Color(1, 1, 1, 1, noadd=True)
        self.rect = Rectangle(pos=widget.pos, size=widget.size, noadd=True)
        self.border_color = Color(1, 1, 1, 1, noadd=True)
        self.edge = Line(rectangle=(*widget.pos, *widget.size), width=dp(1), noadd=True)
        for item in (self.color, self.rect, self.border_color, self.edge):
            group.add(item)
        self.swap = InstructionBatchSwap(canvas, patches, group)

    def apply_flags(self, flags):
        enabled = flags['flat_surfaces']
        if enabled and self.swap is None:
            self.create()
        if self.swap is not None:
            self.swap.enable() if enabled else self.swap.disable()
        self.enabled = enabled
        self.update()

    def update(self, *args):
        if not self.enabled or self.rect is None:
            return
        from .design_tokens import rgba

        widget = self.widget_ref()
        if widget is None:
            return
        down = getattr(widget, 'state', None) == 'down'
        role = getattr(widget, 'role', 'outline')
        primary = self.kind == 'button' and role == 'primary'
        fill = 'accent' if primary else ('surface2' if down else 'surface')
        border = 'accent' if (down or getattr(widget, 'focus', False)) else 'border'
        color = rgba(fill)
        self.color.rgba = (
            tuple(v * 0.8 for v in color[:3]) + (1,) if primary and down else color
        )
        self.border_color.rgba = rgba(border)
        self.rect.pos, self.rect.size = widget.pos, widget.size
        self.edge.rectangle = (*widget.pos, *widget.size)

    def restore(self):
        if self.swap is not None:
            self.swap.disable()
        self.enabled = False

    def snapshot(self):
        return {
            'kind': self.kind,
            'flat': self.enabled,
            'original_patch_kept': self.swap is not None,
        }


def stencil_block(canvas, start, end):
    logical = [x for x in canvas.children if type(x).__name__ != 'BindTexture']
    names = [type(x).__name__ for x in logical]
    positions = [
        i
        for i in range(len(logical) - 2)
        if names[i : i + 3] == [start, 'Rectangle', end]
    ]
    if len(positions) != 1:
        raise ValueError('Pinned ScrollView stencil sequence changed')
    return logical[positions[0] : positions[0] + 3]


class ScrollGraphics:
    def __init__(self, runtime, scroll, label):
        from kivy.clock import Clock

        self.runtime_ref, self.scroll_ref = weakref.ref(runtime), weakref.ref(scroll)
        self.label = label
        self.scissor_enabled = self.cull_enabled = False
        self.push = self.pop = self.before_swap = self.after_swap = None
        self.culler = None
        self.body_ref = None
        self.stopped = False
        self.status = 'BASELINE'
        self.recycled = any(c.__name__ == 'RecycleView' for c in type(scroll).__mro__)
        self.trigger = Clock.create_trigger(self.stage, -1)
        self.finalize_trigger = Clock.create_trigger(self.update, -1)
        self.layout_retries = 0
        scroll.bind(
            pos=self.changed,
            size=self.changed,
            scroll_y=self.changed,
            _viewport=self.parent_changed,
            parent=self.parent_changed,
        )
        self.trigger()

    def parent_changed(self, *args):
        if not self.stopped:
            self.trigger()

    def changed(self, *args):
        if not self.stopped and (self.scissor_enabled or self.cull_enabled):
            self.trigger()

    def stage(self, dt=0):
        self.layout_retries = 0
        self.finalize_trigger()

    def modal(self):
        runtime, scroll = self.runtime_ref(), self.scroll_ref()
        if runtime is None or scroll is None:
            return
        parent = scroll.parent
        seen = {id(scroll)}
        # Kivy Window.parent is Window itself, not None.
        # Also bound unexpected detached/proxy cycles without changing layout.
        while parent is not None and parent is not runtime.window:
            if id(parent) in seen:
                return
            seen.add(id(parent))
            if any(c.__name__ == 'ModalView' for c in type(parent).__mro__):
                runtime.register_modal(parent)
                return
            parent = getattr(parent, 'parent', None)

    def create_scissor(self):
        from kivy.graphics.scissor_instructions import ScissorPop, ScissorPush

        scroll = self.scroll_ref()
        before = stencil_block(scroll.canvas.before, 'StencilPush', 'StencilUse')
        after = stencil_block(scroll.canvas.after, 'StencilUnUse', 'StencilPop')
        self.push, self.pop = ScissorPush(noadd=True), ScissorPop(noadd=True)
        self.before_swap = InstructionBatchSwap(scroll.canvas.before, before, self.push)
        self.after_swap = InstructionBatchSwap(scroll.canvas.after, after, self.pop)

    def apply_flags(self, flags):
        scroll = self.scroll_ref()
        if scroll is None:
            return
        wanted = flags['scissor']
        if wanted:
            x, y, width, height = scissor_rectangle(scroll)
            if self.before_swap is None:
                self.create_scissor()
            self.push.pos, self.push.size = (x, y), (width, height)
            self.before_swap.enable()
            self.after_swap.enable()
        elif self.before_swap is not None:
            self.before_swap.disable()
            self.after_swap.disable()
        self.scissor_enabled = wanted
        self.cull_enabled = flags['cull_offscreen']
        if not self.cull_enabled and self.culler is not None:
            self.culler.restore()
        self.trigger()

    def update(self, dt=0):
        runtime, scroll = self.runtime_ref(), self.scroll_ref()
        if runtime is None or scroll is None:
            return
        self.modal()
        body = getattr(scroll, '_viewport', None)
        previous = self.body_ref() if self.body_ref is not None else None
        if previous is not body:
            if self.culler is not None:
                self.culler.restore()
                self.culler = None
            if previous is not None:
                previous.unbind(
                    children=self.changed, size=self.changed, pos=self.changed
                )
            self.body_ref = weakref.ref(body) if body is not None else None
            if body is not None:
                body.bind(children=self.changed, size=self.changed, pos=self.changed)
        if not (self.scissor_enabled or self.cull_enabled):
            return
        layout = getattr(body, '_trigger_layout', None)
        matrix = getattr(scroll, '_trigger_update_from_scroll', None)
        if getattr(layout, 'is_triggered', False) or getattr(
            matrix, 'is_triggered', False
        ):
            if self.layout_retries < 4:
                self.layout_retries += 1
                self.finalize_trigger()
                return
            self.restore()
            self.status = 'UNVERIFIED_LAYOUT_NOT_SETTLED'
            return
        try:
            if self.scissor_enabled:
                x, y, width, height = scissor_rectangle(scroll)
                self.push.pos = x, y
                self.push.size = width, height
            if self.culler is not None and self.culler.body is not body:
                self.culler.restore()
                self.culler = None
            if self.cull_enabled and body is not None and not self.recycled:
                if self.culler is None:
                    self.culler = ChildCanvasCull(body)
                viewport = window_rectangle(scroll)
                visible = [
                    w.canvas
                    for w in body.children
                    if intersects(window_rectangle(w), viewport)
                ]
                self.culler.update(visible)
                self.status = self.culler.status
            else:
                self.status = (
                    'ALREADY_RECYCLED_BOUNDED' if self.recycled else 'BASELINE'
                )
        except ValueError as error:
            self.restore()
            self.status = 'UNVERIFIED_GRAPHICS_STRUCTURE'
            runtime.error('scroll_graphics', error)

    def restore(self):
        if self.before_swap is not None:
            self.before_swap.disable()
            self.after_swap.disable()
        if self.culler is not None:
            self.culler.restore()
        self.scissor_enabled = self.cull_enabled = False

    def stop(self):
        self.stopped = True
        self.restore()
        self.trigger.cancel()
        self.finalize_trigger.cancel()

    def snapshot(self):
        return {
            'scroll': self.label,
            'scissor': self.scissor_enabled,
            'cull_requested': self.cull_enabled,
            'status': self.status,
            'hidden_child_canvases': self.culler.hidden
            if self.culler is not None
            else 0,
            'recycled': self.recycled,
            'clip_rect': list(self.push.pos) + list(self.push.size)
            if self.scissor_enabled
            else None,
            'canvas_before': [
                type(x).__name__ for x in self.scroll_ref().canvas.before.children
            ],
            'canvas_after': [
                type(x).__name__ for x in self.scroll_ref().canvas.after.children
            ],
            'original_stencil_restored': all(
                not swap.enabled
                and all(x in swap.canvas.children for x in swap.originals)
                for swap in (self.before_swap, self.after_swap)
                if swap is not None
            )
            if not self.scissor_enabled
            else False,
        }
