"""Exercise the actual UI method without importing Kivy/creating a local window."""

import ast
from pathlib import Path
from types import SimpleNamespace


def method():
    tree = ast.parse(
        (
            Path(__file__).parents[1] / 'src/nte_gear_optimizer_app/console_menu.py'
        ).read_text(encoding='utf-8')
    )
    cls = next(
        n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'ConsoleMenu'
    )
    node = next(
        n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == 'back'
    )
    ns = {}
    exec(
        compile(
            ast.Module(body=[node], type_ignores=[]), 'actual_console_back', 'exec'
        ),
        ns,
    )
    return ns['back']


def owner(active=True):
    popup = object()
    calls = []
    obj = SimpleNamespace(
        popup=popup,
        root=SimpleNamespace(
            drag=False, pending=None, cancel=lambda reason: calls.append(reason)
        ),
        selected='one',
        notice='',
        footer=SimpleNamespace(text=''),
        board=SimpleNamespace(redraw=lambda: calls.append('draw')),
        refresh=lambda: calls.append('refresh'),
        app=SimpleNamespace(active_debug=(popup if active else object(), {})),
    )
    return obj, calls


def test_underlying_console_does_not_consume_back_from_another_dialog():
    obj, calls = owner(False)
    assert method()(obj) is False
    assert obj.selected == 'one' and calls == []


def test_top_console_selection_still_cancels_before_leaving():
    obj, calls = owner(True)
    assert method()(obj) is True and obj.selected is None and calls == ['refresh']
