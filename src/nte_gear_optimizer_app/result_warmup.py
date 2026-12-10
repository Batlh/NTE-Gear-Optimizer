"""One-shot result texture preparation on the GL/UI thread, never in gestures."""

from contextlib import contextmanager
import threading
import time
import weakref


@contextmanager
def texture_binding_guard():
    # This function is called only after the application's GL context exists.
    from kivy.graphics.opengl import (
        GL_ACTIVE_TEXTURE,
        GL_TEXTURE0,
        GL_TEXTURE_2D,
        GL_TEXTURE_BINDING_2D,
        glActiveTexture,
        glBindTexture,
        glGetIntegerv,
    )

    active = glGetIntegerv(GL_ACTIVE_TEXTURE)[0]
    glActiveTexture(GL_TEXTURE0)
    bound = glGetIntegerv(GL_TEXTURE_BINDING_2D)[0]
    try:
        yield
    finally:
        # Restore actual GL state as well as avoiding canvas reparenting. This
        # keeps Kivy's cached texture binding consistent with the native state.
        glActiveTexture(GL_TEXTURE0)
        glBindTexture(GL_TEXTURE_2D, bound)
        glActiveTexture(active)


def pending_layout(widgets):
    return any(
        getattr(getattr(widget, name, None), 'is_triggered', False)
        for widget in widgets
        for name in ('_trigger_layout', '_trigger_texture')
    )


def prepare_textures(body, guard=texture_binding_guard):
    widgets = list(body.walk())
    # Flush label text only when actually pending. A settled retained page does
    # not need a new CPU texture or layout on each entry.
    for widget in widgets:
        update = getattr(widget, 'texture_update', None)
        pending = getattr(
            getattr(widget, '_trigger_texture', None), 'is_triggered', False
        )
        if callable(update) and (pending or getattr(widget, 'texture', None) is None):
            update()
    if pending_layout(widgets):
        return {'status': 'WAITING_FOR_LAYOUT'}
    textures, seen_nodes = {}, set()

    def collect(node):
        if id(node) in seen_nodes:
            return
        seen_nodes.add(id(node))
        texture = getattr(node, 'texture', None)
        if texture is not None:
            # Regions delegate binds to their owner; identify the real storage
            # texture to deduplicate and verify allocation, including atlases.
            owners = set()
            while getattr(texture, 'owner', None) is not None:
                assert id(texture) not in owners, 'Texture owner cycle'
                owners.add(id(texture))
                texture = texture.owner
            textures[id(texture)] = texture
        for child in getattr(node, 'children', ()):
            collect(child)

    for widget in widgets:
        collect(widget)
        canvas = getattr(widget, 'canvas', None)
        if canvas is not None:
            # Existing before/after groups are already canvas children.
            # Accessing those properties could create new empty groups.
            collect(canvas)
    allocations = []
    with guard():
        for texture in textures.values():
            before = texture.id
            texture.bind()
            after = texture.id
            assert after > 0, 'Texture did not receive a GL name'
            if before <= 0:
                allocations.append({'before': before, 'after': after})
    return {
        'status': 'PREPARED',
        'widgets': len(widgets),
        'textures': len(textures),
        'first_allocations': allocations,
        'scope': 'Public Texture.bind including pending pixel callbacks, outside gestures. Not a GPU completion/fence measurement.',
    }


class ResultTextureWarmup:
    def __init__(
        self,
        clock,
        busy,
        current,
        emit,
        timer=time.perf_counter,
        prepare=prepare_textures,
    ):
        self.clock, self.busy, self.current, self.emit = clock, busy, current, emit
        self.timer, self.prepare = timer, prepare
        self.thread = threading.get_ident()
        self.event = None
        self.generation = 0
        self.pending = None
        self.last = {'status': 'NOT_REQUESTED'}
        self.records = []

    def request(self, body, reason='result_page_entry'):
        self.cancel('SUPERSEDED')
        self.pending = weakref.ref(body)
        generation = self.generation
        queued = self.timer()
        self.last = {'status': 'QUEUED', 'reason': reason, 'generation': generation}
        attempts = 0
        work_ms = 0.0

        def execute(dt):
            nonlocal attempts, work_ms
            if generation != self.generation:
                return
            body = self.pending() if self.pending else None
            if body is None or not self.current(body):
                self.cancel('STALE_PAGE')
                return
            if self.busy():
                self.last['status'] = 'DEFERRED_ACTIVE_CONTACT_OR_GESTURE'
                self.event = self.clock.schedule_once(execute, 0.05)
                return
            started = self.timer()
            try:
                assert threading.get_ident() == self.thread, 'Warmup outside UI thread'
                row = self.prepare(body)
            except Exception as error:
                row = {
                    'status': 'UNVERIFIED_PREWARM_FAILED',
                    'error': type(error).__name__,
                    'reason': str(error),
                }
            last_ms = max(0.0, (self.timer() - started) * 1000)
            work_ms += last_ms
            attempts += 1
            if row['status'] == 'WAITING_FOR_LAYOUT':
                if attempts < 10:
                    self.last['status'] = 'WAITING_FOR_LAYOUT'
                    self.event = self.clock.schedule_once(execute, 0)
                    return
                row = {'status': 'UNVERIFIED_LAYOUT_NOT_SETTLED'}
            self.event = self.pending = None
            self.last = {
                **row,
                'generation': generation,
                'duration_ms': round(work_ms, 4),
                'last_attempt_ms': round(last_ms, 4),
                'attempts': attempts,
                'entry_to_completion_ms': round((self.timer() - queued) * 1000, 4),
                'outside_gesture': True,
            }
            self.records.append(dict(self.last))
            self.records = self.records[-16:]
            self.emit('result_texture_warmup', **self.last)
            self.emit(
                'performance',
                operation='result_texture_warmup',
                duration_ms=self.last['duration_ms'],
                over_100_ms=self.last['duration_ms'] > 100,
                endpoint='outside_gesture',
                step=4,
            )

        self.event = self.clock.schedule_once(execute, -1)

    def cancel(self, reason):
        self.generation += 1
        if self.event is not None:
            self.event.cancel()
        self.event = self.pending = None
        self.last = {'status': reason}

    def snapshot(self):
        return {'last': dict(self.last), 'recent': [dict(row) for row in self.records]}
