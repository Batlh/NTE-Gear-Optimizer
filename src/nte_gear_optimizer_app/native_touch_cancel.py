"""Generation-bound Android CANCEL, before any Kivy release callbacks.

SDL receives CANCEL as usual and clears its native/provider finger state.
Only the resulting UI release is suppressed. No timing heuristic, no global
input lock, no JNI polling and no Python callback for MOVE events.
"""

from collections import defaultdict, deque
from queue import Empty, SimpleQueue


class TouchCancellation:
    def __init__(self, cancel):
        self.cancel = cancel
        self.queue = SimpleQueue()
        self.pending = defaultdict(deque)
        self.contacts = {}
        self.cancelled = set()
        self.cleaned = set()
        self.status = 'PENDING'

    def receive(self, kind, pointer, generation):
        self.queue.put((kind, pointer, generation))

    def process(self, events):
        while True:
            try:
                kind, pointer, generation = self.queue.get_nowait()
            except Empty:
                break
            token = (pointer, generation)
            if kind == 0:
                self.pending[pointer].append(token)
            elif kind == 3:
                self.cancelled.add(token)
        # CANCEL may arrive before SDL has exposed its translated end event.
        for token, touch in list(self.contacts.values()):
            self.clean(token, touch)
        result = []
        for kind, touch in events:
            if getattr(touch, 'device', None) != 'sdl':
                result.append((kind, touch))
                continue
            pointer = int(touch.id)
            if kind == 'begin' and self.pending[pointer]:
                token = self.pending[pointer].popleft()
                self.contacts[touch.uid] = (token, touch)
                if not self.pending[pointer]:
                    del self.pending[pointer]
            pair = self.contacts.get(touch.uid)
            if pair is None or pair[0] not in self.cancelled:
                result.append((kind, touch))
            else:
                self.clean(*pair)
                if kind == 'end':
                    touch.dispatch_done()
            if kind == 'end' and pair is not None:
                self.contacts.pop(touch.uid, None)
                self.cancelled.discard(pair[0])
                self.cleaned.discard(pair[0])
        return result

    def clean(self, token, touch):
        if token in self.cancelled and token not in self.cleaned:
            self.cleaned.add(token)
            touch.ud['nte.cancelled'] = True
            self.cancel(touch)


def cancel_kivy_contact(app, event_loop, touch):
    # Read grabs before console.cancel() ungrabs its own root.
    widgets = [w() for w in touch.grab_list[:] if w() is not None]
    console = app.inventory_menu.console
    state = console.root and (console.root.drag or console.root.pending)
    if state and state['touch'].uid == touch.uid:
        console.root.cancel('ANDROID_ACTION_CANCEL')
    for widget in widgets:
        if hasattr(widget, 'cancel_native_touch'):
            widget.cancel_native_touch(touch)
        if getattr(widget, 'last_touch', None) is touch:
            widget.state = 'normal'
            widget.last_touch = None
            if hasattr(widget, 'press_valid'):
                widget.press_valid = False
        touch.ungrab(widget)
    if touch in event_loop.touches:
        event_loop.touches.remove(touch)
    app.active_touches.discard(touch.uid)
    app.debug.scroll_observer.motion(None, 'end', touch)
    app.debug.finish_route(str(touch.uid))
    app.debug.journal.emit('native_touch_cancel', touch_id=str(touch.uid))


def install_android_touch_cancel(app):
    from android.runnable import run_on_ui_thread
    from jnius import PythonJavaClass, autoclass, java_method
    from kivy.base import EventLoop

    bridge = TouchCancellation(lambda touch: cancel_kivy_contact(app, EventLoop, touch))

    class Sink(PythonJavaClass):
        __javainterfaces__ = [
            'io/github/batlh/nte_gear_optimizer/NteTouchCancellation$Sink'
        ]
        __javacontext__ = 'app'

        @java_method('(IIJ)V')
        def onContact(self, kind, pointer, generation):
            bridge.receive(kind, pointer, generation)

    bridge.sink = Sink()
    # First: a cancelled end must never enter RetainTouch/DoubleTap or widgets.
    EventLoop.postproc_modules.insert(0, bridge)

    @run_on_ui_thread
    def install():
        try:
            native = autoclass(
                'io.github.batlh.nte_gear_optimizer.NteTouchCancellation'
            )
            bridge.status = str(native.install(bridge.sink))
        except Exception as error:
            from .debug_journal import private_traceback

            bridge.status = 'ERROR: ' + private_traceback(error)
        app.debug.journal.emit('native_touch_cancel_install', status=bridge.status)

    install()
    return bridge
