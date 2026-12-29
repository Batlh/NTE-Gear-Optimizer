"""Actual row selector must respect outer clipping and the client, not only list."""

import ast
from pathlib import Path
from types import SimpleNamespace, MethodType


def test_actual_row_selector_never_picks_negative_client_point():
    source = Path(__file__).parents[1] / 'ci/phase2d1c/fixed_windows.py'
    tree = ast.parse(source.read_text(encoding='utf-8'))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef))
    nodes = [
        n
        for n in cls.body
        if isinstance(n, ast.FunctionDef) and n.name in ('visible_rect', 'row')
    ]
    scope = {'Window': SimpleNamespace(width=412, height=500)}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), 'exec'), scope)

    def widget(x, y, w, h):
        return SimpleNamespace(
            pos=(x, y), width=w, height=h, to_window=lambda x, y: (x, y)
        )

    viewport = widget(0, 0, 412, 500)
    selector = widget(8, -70, 388, 100)
    row = widget(8, -51, 388, 100)
    selector.rendered_rows = lambda: [('same-fixture-id', 'same-source-data', row)]
    console = SimpleNamespace(viewport=viewport, selector=selector)
    probe = SimpleNamespace(inventory_menu=SimpleNamespace(console=console))
    probe.visible_rect = MethodType(scope['visible_rect'], probe)
    select = MethodType(scope['row'], probe)
    # Old selector-only intersection has81px and midpoint-10.5. The visible
    # client intersection has30px: insufficient for the unchanged40px guard.
    assert select(console) is None
    selector.pos = (8, 50)
    row.pos = (8, 50)
    assert select(console) == ('same-fixture-id', (202, 100))
    assert select(console, exclude='same-fixture-id') is None
