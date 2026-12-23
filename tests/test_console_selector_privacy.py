"""Exercise the actual selector callback without importing Kivy."""

import ast, json
from pathlib import Path
from types import SimpleNamespace


def select(private):
    tree = ast.parse(
        (Path(__file__).parents[1] / 'src/nte_gear_optimizer_app/app.py').read_text(
            encoding='utf-8'
        )
    )
    cls = next(
        n
        for n in tree.body
        if isinstance(n, ast.ClassDef) and n.name == 'ComparisonApp'
    )
    outer = next(
        n
        for n in cls.body
        if isinstance(n, ast.FunctionDef) and n.name == 'open_selector'
    )
    callback = next(
        n for n in outer.body if isinstance(n, ast.FunctionDef) and n.name == 'select'
    )
    logs = []
    entries = [('PRIVATE_PLAN_ä', 'one'), ('PRIVATE_PLAN_ö', 'two')]
    app = SimpleNamespace(
        debug=SimpleNamespace(
            journal=SimpleNamespace(
                emit=lambda event, **fields: logs.append({'event': event, **fields})
            )
        ),
        selector_specs={'plans': (entries, 'one')},
        active_selector=True,
    )
    ns = {
        'self': app,
        'title': 'plans',
        'entries': entries,
        'private': private,
        'popup': SimpleNamespace(dismiss=lambda **_: None),
        'callback': lambda _: None,
    }
    exec(
        compile(
            ast.Module(body=[callback], type_ignores=[]),
            'actual_selector_callback',
            'exec',
        ),
        ns,
    )
    ns['select']('two')
    return logs


def test_private_plan_names_are_absent_from_generic_selector_events():
    assert 'PRIVATE_PLAN' not in json.dumps(select(True))


def test_ordinary_selector_diagnostics_keep_their_existing_names():
    assert select(False)[0]['new_name'] == 'PRIVATE_PLAN_ö'
