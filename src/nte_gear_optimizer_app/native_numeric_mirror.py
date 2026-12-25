"""Full native editor state, mirrored onto Kivy only on Kivy's UI thread.

No numeric parsing here; existing field-specific validation remains authoritative.
"""

import json


def utf16_index(text, index):
    return len(text[: max(0, index)].encode('utf-16-le')) // 2


def python_index(text, index):
    return len(
        text.encode('utf-16-le')[: max(0, index) * 2].decode(
            'utf-16-le', errors='ignore'
        )
    )


class NumericMirror:
    def __init__(self, native, clock, emit):
        self.native, self.clock, self.emit = native, clock, emit
        self.counter = 0
        self.active = None
        self.fields = {}
        self.revisions = {}
        self.updating = False
        self.context_event = None
        self.private_input = False

    def stop(self):
        if self.active is not None:
            self.flush(self.active)
        if self.context_event is not None:
            self.context_event.cancel()
            self.context_event = None
        self.native.setSink(None)
        self.active = None
        self.fields.clear()
        self.revisions.clear()

    def attach(self, widget):
        # Native editing and visible text must use the same cursor offsets.
        # Parsing/blur normalization still happens in the existing field layer.
        widget.replace_crlf = False
        widget.bind(focus=self.focus_changed)
        for name in (
            'text',
            'cursor',
            'selection_from',
            'selection_to',
            'selection_text',
        ):
            widget.bind(**{name: self.context_changed})

    def receive(self, payload):
        # The callback can arrive on Android's thread. No Kivy access here.
        row = json.loads(str(payload))
        self.clock.schedule_once(lambda dt: self.apply(row), 0)

    def apply(self, row):
        token = row.get('token')
        widget = self.fields.get(token)
        if widget is None or getattr(widget, '_nte_native_token', None) != token:
            return
        if row.get('kind') == 'done':
            if widget is self.active and widget.focus:
                self.flush(widget)
                widget.dispatch('on_text_validate')
            return
        revision = row['revision']
        if revision <= self.revisions.get(token, -1):
            return
        self.revisions[token] = revision
        self.updating = True
        try:
            text = row['text']
            if widget.text != text:
                widget.text = text
            start = python_index(text, row['selectionStart'])
            end = python_index(text, row['selectionEnd'])
            widget.cancel_selection()
            widget.cursor = widget.get_cursor_from_index(end)
            if start != end:
                widget.select_text(min(start, end), max(start, end))
            if (
                not widget.focus
                and not getattr(widget, '_nte_integer_only', False)
                and not getattr(widget, '_nte_textual', False)
            ):
                from .viewmodel import finish_numeric_edit

                finish_numeric_edit(widget, False)
        finally:
            self.updating = False
        self.emit(
            'native_editor_mirrored',
            token=token,
            revision=revision,
            **(
                {'private': True, 'text_length': len(widget.text)}
                if getattr(widget, '_nte_textual', False)
                else {'private': False, 'text': widget.text}
            ),
            selection=[start, end],
        )

    def flush(self, widget):
        token = getattr(widget, '_nte_native_token', None)
        if token is not None:
            row = json.loads(str(self.native.snapshotFor(token)))
            if row:
                self.apply(row)

    def focus_changed(self, widget, focused):
        if focused:
            if self.active is not None and self.active is not widget:
                self.flush(self.active)
            # Tag at capture time: queued Java rows can be drained after blur.
            self.private_input = bool(getattr(widget, '_nte_textual', False))
            if hasattr(self.native, 'setPrivateInput'):
                self.native.setPrivateInput(
                    bool(getattr(widget, '_nte_textual', False))
                )
            self.counter += 1
            token = self.counter
            self.active = widget
            widget._nte_native_token = token
            self.fields[token] = widget
            self.revisions[token] = 0
            while len(self.fields) > 128:
                expired = next(iter(self.fields))
                del self.fields[expired]
                del self.revisions[expired]
            self.send_context()
        else:
            self.flush(widget)
            token = getattr(widget, '_nte_native_token', None)
            self.fields.pop(token, None)
            self.revisions.pop(token, None)
            widget._nte_native_token = None
            if self.active is widget:
                self.active = None
            # Keep the native privacy tag through delayed closing events.
            # The next focused numeric field explicitly resets it.

    def context_changed(self, widget, value):
        if widget is not self.active or self.updating:
            return
        if self.context_event is None:
            self.context_event = self.clock.schedule_once(self.send_context, 0)

    def send_context(self, dt=0):
        self.context_event = None
        widget = self.active
        if widget is None:
            return
        token = widget._nte_native_token
        if widget.selection_text:
            low, high = sorted((int(widget.selection_from), int(widget.selection_to)))
            caret = widget.cursor_index()
            start, end = (high, low) if caret == low else (low, high)
            if caret not in (low, high):
                self.updating = True
                try:
                    widget.cursor = widget.get_cursor_from_index(end)
                finally:
                    self.updating = False
        else:
            start = end = widget.cursor_index()
        self.native.setContext(
            token,
            self.revisions[token],
            widget.text,
            utf16_index(widget.text, start),
            utf16_index(widget.text, end),
        )
        self.emit(
            'native_editor_context',
            token=token,
            revision=self.revisions[token],
            **(
                {'private': True, 'text_length': len(widget.text)}
                if getattr(widget, '_nte_textual', False)
                else {'private': False, 'text': widget.text}
            ),
            selection=[start, end],
        )


def android_numeric_mirror(clock, emit):
    from jnius import PythonJavaClass, autoclass, java_method

    native = autoclass('io.github.batlh.nte_gear_optimizer.NteNativeEditor')
    mirror = NumericMirror(native, clock, emit)

    class Sink(PythonJavaClass):
        __javainterfaces__ = ['io/github/batlh/nte_gear_optimizer/NteNativeEditor$Sink']
        __javacontext__ = 'app'

        @java_method('(Ljava/lang/String;)V')
        def onState(self, value):
            mirror.receive(value)

    mirror.sink = Sink()  # Keep the JNI callback alive for the complete session.
    native.setSink(mirror.sink)
    return mirror
