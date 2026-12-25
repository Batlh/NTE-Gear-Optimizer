"""Private editor capture versus unchanged numeric observations."""

import json
from types import SimpleNamespace
from test_app_2a7_native_mirror import setup, row
from nte_gear_optimizer_app.ime_trace import ImeTrace


def test_private_mirror_retains_actual_text_but_never_journals_it():
    mirror, widget, contexts, _ = setup()
    logs = []
    mirror.emit = lambda event, **fields: logs.append((event, fields))
    widget._nte_textual = True
    widget.text = 'Geheimer Plan ÄÖÜ'
    mirror.send_context()
    mirror.apply(row(widget, 1, 'Geheimer Vergleich ß'))
    assert contexts[-1][2] == 'Geheimer Plan ÄÖÜ'
    assert widget.text == 'Geheimer Vergleich ß'
    assert 'Geheimer' not in json.dumps(logs, ensure_ascii=False)
    assert all(value['private'] for _, value in logs)
    widget._nte_textual = False
    mirror.send_context()
    assert logs[-1][1]['text'] == widget.text


def test_sdl_private_arguments_removed_at_capture_numeric_unchanged():
    private = [True]
    logs = []
    window = SimpleNamespace(bind=lambda **kw: None, unbind=lambda **kw: None)
    trace = ImeTrace(
        window,
        lambda event, **kw: logs.append((event, kw)),
        private_input=lambda: private[0],
    )
    trace.sdl('textedit', ['Einmaliger Planname ü', 0, 20])
    assert 'Planname' not in json.dumps(logs, ensure_ascii=False)
    assert logs[-1][1]['private'] is True
    private[0] = False
    trace.sdl('textinput', ['123,45'])
    assert logs[-1][1]['args'] == ['123,45']
