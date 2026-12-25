"""Test-build input observations; no editing, replay, timing repair or network."""

import json
import time


class ImeTrace:
    def __init__(self, window, emit, *, android=False, private_input=lambda: False):
        self.emit = emit
        self.private_input = private_input
        self.window = window
        self.native = None
        if android:
            from jnius import autoclass

            self.native = autoclass(
                'io.github.batlh.nte_gear_optimizer.NteImeConnection'
            )
            self.native.setEnabled(True)
            # Pinned Kivy recipe exposes raw SDL arguments before dispatch.
            window._nte_sdl_observer = self.sdl
        else:
            window.bind(on_textinput=self.textinput, on_textedit=self.textedit)

    def sdl(self, action, args):
        if action not in ('textinput', 'textedit', 'keydown', 'keyup'):
            return
        self.emit(
            'sdl_input_raw',
            action=action,
            **(
                {'private': True, 'arg_lengths': [len(str(v)) for v in args]}
                if self.private_input()
                else {'private': False, 'args': list(args)}
            ),
            monotonic_ns=time.monotonic_ns(),
        )

    def textinput(self, window, text):
        self.sdl('textinput', [text])

    def textedit(self, window, text):
        # Desktop public event omits native start/length. Never invent them.
        self.sdl('textedit', [text, None, None])

    def drain(self):
        if self.native is not None:
            data = json.loads(str(self.native.drain()))
            for row in data['events']:
                self.emit('android_input_connection', **row)
            if data['dropped']:
                self.emit('android_input_trace_dropped', count=data['dropped'])

    def stop(self):
        self.drain()
        if self.native is not None:
            self.native.setEnabled(False)
            self.window._nte_sdl_observer = None
        else:
            self.window.unbind(on_textinput=self.textinput, on_textedit=self.textedit)
