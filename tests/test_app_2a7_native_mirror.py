import json
from types import SimpleNamespace

from nte_gear_optimizer_app.native_numeric_mirror import (
    NumericMirror,
    python_index,
    utf16_index,
)


class Widget:
    # Match the real Kivy text property's only normalization, not an always-
    # permissive string fake. Native attachment must explicitly disable it.
    @property
    def text(self):
        return getattr(self, '_raw', '')

    @text.setter
    def text(self, value):
        self._raw = (
            value.replace('\r\n', '\n')
            if getattr(self, 'replace_crlf', True)
            else value
        )

    def __init__(self, text='15', focused=True):
        self.text = text
        self.focus = focused
        self.cursor = (len(text), 0)
        self.selection_text = ''
        self.selection_from = self.selection_to = len(text)
        self.dispatched = []
        self.bindings = {}

    def bind(self, **kw):
        self.bindings.update(kw)

    def cancel_selection(self):
        self.selection_text = ''

    def get_cursor_from_index(self, index):
        return (index, 0)

    def cursor_index(self):
        return self.cursor[0]

    def select_text(self, start, end):
        if end < start:
            raise Exception('end must be superior to start')
        self.selection_from, self.selection_to = start, end
        self.selection_text = self.text[start:end]

    def dispatch(self, event):
        self.dispatched.append(event)
        self.focus = False


def setup(text='15'):
    requests, callbacks, logs = [], [], []
    native = SimpleNamespace(
        setContext=lambda *args: requests.append(args), snapshotFor=lambda token: '{}'
    )

    def schedule(cb, dt):
        callbacks.append(cb)
        return SimpleNamespace(cancel=lambda: None)

    clock = SimpleNamespace(schedule_once=schedule)
    mirror = NumericMirror(native, clock, lambda *args, **kw: logs.append((args, kw)))
    widget = Widget(text)
    mirror.attach(widget)
    mirror.focus_changed(widget, True)
    return mirror, widget, requests, callbacks


def row(widget, revision, text, start=None, end=None, kind='state'):
    start = len(text) if start is None else start
    end = start if end is None else end
    return {
        'kind': kind,
        'token': widget._nte_native_token,
        'revision': revision,
        'text': text,
        'selectionStart': utf16_index(text, start),
        'selectionEnd': utf16_index(text, end),
    }


def test_focus_supplies_whole_existing_value_and_cursor():
    mirror, widget, requests, _ = setup()
    assert requests == [(1, 0, '15', 2, 2)]
    assert set(widget.bindings) == {
        'text',
        'focus',
        'cursor',
        'selection_from',
        'selection_to',
        'selection_text',
    }


def test_native_full_replacement_is_not_appended_to_old_kivy_value():
    mirror, widget, _, _ = setup()
    mirror.apply(row(widget, 1, '1.5', 2))
    assert widget.text == '1.5'
    assert widget.cursor == (2, 0)


def test_receive_never_touches_kivy_from_android_callback_thread():
    mirror, widget, _, callbacks = setup()
    mirror.receive(json.dumps(row(widget, 1, '9')))
    assert widget.text == '15'
    assert len(callbacks) == 1
    callbacks.pop()(0)
    assert widget.text == '9'


def test_out_of_order_and_duplicate_native_echo_cannot_overwrite_newer_state():
    mirror, widget, _, _ = setup()
    mirror.apply(row(widget, 2, '156'))
    mirror.apply(row(widget, 1, '1'))
    mirror.apply(row(widget, 2, 'stale'))
    assert widget.text == '156'


def test_old_focus_token_cannot_overwrite_refocused_same_widget():
    mirror, widget, _, _ = setup()
    old = row(widget, 5, 'stale')
    mirror.focus_changed(widget, True)
    mirror.apply(old)
    assert widget.text == '15'


def test_old_field_snapshot_does_not_write_into_new_field():
    mirror, first, requests, _ = setup()
    second = Widget('20')
    mirror.attach(second)
    mirror.focus_changed(second, True)
    mirror.apply(row(first, 1, '156'))
    assert first.text == '156'
    assert second.text == '20'
    assert requests[-1] == (2, 0, '20', 2, 2)


def test_blur_flushes_latest_native_before_existing_decimal_normalization():
    mirror, widget, _, _ = setup()
    mirror.native.snapshotFor = lambda token: json.dumps(row(widget, 3, '2560.'))
    widget.focus = False
    mirror.focus_changed(widget, False)
    assert widget.text == '2560'
    assert mirror.active is None


def test_done_uses_existing_validate_action_and_does_not_repeat_from_snapshot():
    mirror, widget, _, _ = setup()
    mirror.native.snapshotFor = lambda token: json.dumps(row(widget, 2, '1.5'))
    mirror.apply(row(widget, 2, '1.5', kind='done'))
    mirror.apply(row(widget, 2, '1.5', kind='done'))
    assert widget.text == '1.5'
    assert widget.dispatched == ['on_text_validate']


def test_selection_and_utf16_are_preserved_without_dropping_invalid_characters():
    mirror, widget, _, _ = setup()
    mirror.apply(row(widget, 1, '80😀8', 2, 3))
    assert widget.text == '80😀8'
    assert widget.selection_text == '😀'
    assert widget.cursor == (3, 0)
    assert utf16_index('80😀8', 3) == 4
    assert python_index('80😀8', 4) == 3
    assert python_index('80😀8', 3) == 2


def test_context_echoes_are_revision_bound_and_coalesced():
    mirror, widget, requests, callbacks = setup()
    mirror.apply(row(widget, 5, '123'))
    widget.cursor = (1, 0)
    mirror.context_changed(widget, widget.cursor)
    mirror.context_changed(widget, widget.cursor)
    assert len(callbacks) == 1
    callbacks.pop()(0)
    assert requests[-1] == (1, 5, '123', 1, 1)


def test_retained_token_cache_is_bounded():
    mirror, widget, _, _ = setup()
    for _ in range(200):
        mirror.focus_changed(widget, True)
    assert len(mirror.fields) == len(mirror.revisions) == 128


def test_stop_disconnects_native_callback_and_retained_field_tokens():
    mirror, widget, _, _ = setup()
    sinks = []
    mirror.native.setSink = sinks.append
    pending = row(widget, 3, 'stale')
    mirror.stop()
    mirror.apply(pending)
    assert sinks == [None]
    assert mirror.fields == mirror.revisions == {}
    assert mirror.active is None
    assert widget.text == '15'


def test_blur_retires_token_after_flushing_and_rejects_late_native_writes():
    mirror, widget, _, _ = setup()
    late = row(widget, 9, '999')
    mirror.native.snapshotFor = lambda token: json.dumps(row(widget, 3, '1.5'))
    widget.focus = False
    mirror.focus_changed(widget, False)
    assert widget.text == '1,5'
    mirror.apply(late)
    assert widget.text == '1,5'
    assert widget._nte_native_token is None


def test_new_selection_flushes_old_field_before_global_model_changes():
    from pathlib import Path
    import ast

    source = (
        Path(__file__).resolve().parents[1] / 'src/nte_gear_optimizer_app/app.py'
    ).read_text(encoding='utf-8')
    tree = ast.parse(source)
    app = next(
        n
        for n in tree.body
        if isinstance(n, ast.ClassDef) and n.name == 'ComparisonApp'
    )
    for name in ('change', 'profile_change'):
        method = next(
            n for n in app.body if isinstance(n, ast.FunctionDef) and n.name == name
        )
        events = []
        fake = SimpleNamespace(
            dismiss_keyboard=lambda: events.append('flush'),
            vm=SimpleNamespace(set_override=lambda *args: events.append('mutate')),
            render=lambda: events.append('render'),
            persist_completed_change=lambda: None,
        )
        code = ast.Module(body=[method], type_ignores=[])
        ns = {}
        exec(
            compile(
                ast.fix_missing_locations(code), '<actual selection method>', 'exec'
            ),
            ns,
        )
        if name == 'change':
            ns[name](fake, lambda value: events.append('mutate'), None)
        else:
            ns[name](fake, 'key', None)
        assert events == ['flush', 'mutate', 'render']


def test_native_reverse_selection_keeps_highlight_and_caret_separate():
    mirror, widget, _, _ = setup()
    mirror.apply(row(widget, 1, '15', 2, 0))
    assert widget.text == '15'
    assert widget.selection_text == '15'
    assert widget.cursor == (0, 0)
    assert (widget.selection_from, widget.selection_to) == (0, 2)


def test_reverse_kivy_selection_is_sent_with_real_native_caret():
    mirror, widget, requests, _ = setup()
    widget.selection_from, widget.selection_to = 0, 2
    widget.selection_text = '15'
    widget.cursor = (0, 0)
    mirror.send_context()
    assert requests[-1] == (1, 0, '15', 2, 0)


def test_visible_selection_without_text_or_cursor_change_notifies_native():
    mirror, widget, requests, callbacks = setup()
    widget.select_text(0, 2)
    widget.bindings['selection_text'](widget, widget.selection_text)
    assert len(callbacks) == 1
    callbacks.pop()(0)
    assert requests[-1] == (1, 0, '15', 0, 2)


def test_select_all_with_caret_inside_is_representable_in_both_editors():
    mirror, widget, requests, _ = setup('1234')
    widget.cursor = (1, 0)
    widget.select_text(0, 4)
    mirror.send_context()
    assert widget.cursor == (4, 0)
    assert widget.selection_text == '1234'
    assert requests[-1] == (1, 0, '1234', 0, 4)


def test_native_text_identity_preserves_pasted_line_endings_and_caret():
    mirror, widget, _, _ = setup()
    mirror.apply(row(widget, 1, '\r\n15', 4))
    assert widget.replace_crlf is False
    assert widget.text == '\r\n15'
    assert widget.cursor == (4, 0)


def test_named_comparison_native_text_is_not_numeric_normalized():
    mirror, widget, requests, _ = setup('Saved')
    widget._nte_textual = True
    assert requests[0][2] == 'Saved'
    mirror.apply(row(widget, 1, 'Änderung – ü ß 🥝.'))
    widget.focus = False
    mirror.apply(row(widget, 2, 'Änderung – ü ß 🥝.'))
    assert widget.text == 'Änderung – ü ß 🥝.'
    mirror.focus_changed(widget, False)
    assert mirror.active is None
