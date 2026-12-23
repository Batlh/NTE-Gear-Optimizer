"""Conservative child-canvas culling; original masks/rounding stay untouched."""

import weakref
from .canvas_variants import ChildCanvasCull, intersects, window_rectangle

_runtime = None


def activate_runtime(runtime):
    global _runtime
    _runtime = weakref.ref(runtime) if runtime is not None else None


class ScrollGraphics:
    def __init__(self, runtime, scroll, label):
        from kivy.clock import Clock

        self.runtime_ref, self.scroll_ref = weakref.ref(runtime), weakref.ref(scroll)
        self.label = label
        self.cull_enabled = False
        self.original_before = tuple(scroll.canvas.before.children)
        self.original_after = tuple(scroll.canvas.after.children)
        self.culler = None
        self.body_ref = None
        self.stopped = False
        self.status = 'BASELINE'
        self.recycled = bool(getattr(scroll, 'bounded_pool', False)) or any(
            c.__name__ == 'RecycleView' for c in type(scroll).__mro__
        )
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
        if not self.stopped and self.cull_enabled:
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

    def apply_standard(self):
        runtime = self.runtime_ref()
        override = runtime.result_cull_override if runtime is not None else None
        if self.label == 'step4' and override is False:
            self.restore()
            self.status = 'TEST_RESULT_CULL_OFF'
        else:
            self.cull_enabled = True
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
        if not self.cull_enabled:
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
        if self.culler is not None:
            self.culler.restore()
        self.cull_enabled = False

    def stop(self):
        self.stopped = True
        self.restore()
        self.trigger.cancel()
        self.finalize_trigger.cancel()

    def snapshot(self):
        # A closed selector may be collected while its observer is still
        # reachable by a scheduled diagnostic. Hold a live view for the whole
        # read, or report no observation; never invent stencil preservation.
        scroll = self.scroll_ref()
        if scroll is None:
            return None
        return {
            'scroll': self.label,
            'cull_requested': self.cull_enabled,
            'status': self.status,
            'hidden_child_canvases': self.culler.hidden
            if self.culler is not None
            else 0,
            'recycled': self.recycled,
            'canvas_before': [type(x).__name__ for x in scroll.canvas.before.children],
            'canvas_after': [type(x).__name__ for x in scroll.canvas.after.children],
            'original_stencil_preserved': (
                tuple(scroll.canvas.before.children) == self.original_before
                and tuple(scroll.canvas.after.children) == self.original_after
            ),
        }
