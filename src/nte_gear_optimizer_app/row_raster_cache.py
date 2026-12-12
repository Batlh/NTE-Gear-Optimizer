"""WITHDRAWN experiment, retained as required; not instantiated by the app.

Native Windows results: Draw up to 86ms and strict pixel guard failed.
The production inventory selector uses its original live row canvas.

Bounded reusable row render targets. Widgets/IDs/touch handling stay live.

No Kivy import until the native backend is actually constructed on the UI
thread. Pending/failed captures always restore the original canvas: an old
bitmap may never represent a newly bound item ID.
"""


class RowRasterCache:
    fields = (
        'value',
        'name',
        'text',
        'state',
        'disabled',
        'size',
        'font_size',
        'font_name',
        'color',
        'background_normal',
        'background_down',
    )

    def __init__(self, row, schedule, backend=None):
        self.row = row
        self.canvas = row.parent.canvas
        self.source = row.canvas
        self.backend = backend or KivyRowBackend()
        self.frame = None
        self.closed = False
        self.capturing = False
        self.dirty = True
        self.stats = {
            'allocations': 0,
            'captures': 0,
            'live_fallbacks': 0,
            'failures': 0,
        }
        self.trigger = schedule(self.capture)
        self.bindings = {k: self.invalidate for k in self.fields}
        self.bindings.update(pos=self.moved, opacity=self.opacity)
        row.bind(**self.bindings)
        self.trigger()

    def live(self):
        if self.frame and self.frame.display in self.canvas.children:
            index = self.canvas.children.index(self.frame.display)
            self.canvas.remove(self.frame.display)
            self.canvas.insert(index, self.source)
            self.stats['live_fallbacks'] += 1

    def invalidate(self, *_):
        if self.closed:
            return
        self.dirty = True
        if not self.capturing:
            self.live()
        self.trigger()

    def moved(self, *_):
        if self.frame:
            self.backend.geometry(self.frame, self.row)

    def opacity(self, *_):
        if self.frame:
            self.backend.geometry(self.frame, self.row)
        if self.row.opacity > 0 and self.dirty:
            self.trigger()

    def capture(self, *_):
        if self.closed or not self.dirty:
            return
        self.live()
        self.capturing = True
        try:
            size = self.backend.size(self.row)
            if self.frame is None or self.frame.size != size:
                self.frame = self.backend.allocate(self.row, self.invalidate)
                self.stats['allocations'] += 1
            if self.row.opacity <= 0:
                return
            self.dirty = False
            index = self.canvas.children.index(self.source)
            self.canvas.remove(self.source)
            try:
                self.backend.render(self.frame, self.source, self.row)
            finally:
                self.canvas.insert(index, self.source)
            self.stats['captures'] += 1
            if not self.dirty:
                self.canvas.remove(self.source)
                self.canvas.insert(index, self.frame.display)
                self.backend.geometry(self.frame, self.row)
        except Exception as error:
            self.dirty = False
            self.stats['failures'] += 1
            self.last_error = type(error).__name__ + ': ' + str(error)
            self.live()
        finally:
            self.capturing = False
        if self.dirty and self.row.opacity > 0:
            self.trigger()

    def close(self):
        self.closed = True
        self.trigger.cancel()
        self.live()
        self.row.unbind(**self.bindings)


class KivyRowBackend:
    def size(self, row):
        from math import ceil

        return (max(1, ceil(row.width)), max(1, ceil(row.height)))

    def allocate(self, row, reload):
        from types import SimpleNamespace
        from kivy.graphics import (
            Fbo,
            ClearColor,
            ClearBuffers,
            Translate,
            InstructionGroup,
            Color,
            Rectangle,
        )
        from .design_tokens import rgba

        fbo = Fbo(size=self.size(row), with_stencilbuffer=True)
        # Inventory modal uses this exact opaque surface. Compositing the
        # original rounded button against it avoids double-alpha fringes.
        with fbo:
            ClearColor(*rgba('surface'))
            ClearBuffers()
            translation = Translate(-row.x, -row.y, 0)
        display = InstructionGroup()
        color = Color(1, 1, 1, row.opacity)
        rectangle = Rectangle(texture=fbo.texture, pos=row.pos, size=row.size)
        display.add(color)
        display.add(rectangle)
        from .result_warmup import texture_binding_guard

        with texture_binding_guard():
            fbo.draw()
        fbo.add_reload_observer(reload)
        return SimpleNamespace(
            fbo=fbo,
            size=self.size(row),
            display=display,
            rectangle=rectangle,
            color=color,
            translation=translation,
        )

    def render(self, frame, source, row):
        from .result_warmup import texture_binding_guard

        pending = getattr(row, '_trigger_texture', None)
        if getattr(pending, 'is_triggered', False):
            pending.cancel()
            row.texture_update()
        # KV canvas expressions are deferred until Builder.sync(). This
        # capture runs before the normal pre-draw sync: row.pos/text may
        # already be current while its vertices still use the old position.
        # Synchronize after a pending label update and before offscreen draw.
        # This runs only for a dirty/newly visible row, never for mere motion.
        from kivy.lang import Builder

        Builder.sync()
        frame.translation.x = -row.x
        frame.translation.y = -row.y
        with texture_binding_guard():
            frame.fbo.add(source)
            try:
                frame.fbo.draw()
            finally:
                frame.fbo.remove(source)

    def geometry(self, frame, row):
        frame.rectangle.pos = row.pos
        frame.rectangle.size = row.size
        frame.color.a = row.opacity
