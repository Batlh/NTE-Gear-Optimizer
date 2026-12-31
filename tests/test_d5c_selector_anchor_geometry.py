"""Pure last-rendered geometry regression; no Kivy window or fake input event."""

import ast
from math import floor
from pathlib import Path


def test_parent_resize_does_not_reinterpret_old_scroll_fraction_with_new_extent():
    source = (
        Path(__file__).parents[1] / 'src/nte_gear_optimizer_app/inventory_selector.py'
    )
    tree = ast.parse(source.read_text(encoding='utf-8'))
    cls = next(
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == 'InventorySelector'
    )
    methods = [
        node
        for node in cls.body
        if isinstance(node, ast.FunctionDef)
        and node.name in {'viewport_anchor', 'restore_anchor'}
    ]
    namespace = {'floor': floor}
    module = ast.Module(
        body=[
            ast.ClassDef(
                name='Selector',
                bases=[],
                keywords=[],
                body=methods,
                decorator_list=[],
                type_params=[],
            )
        ],
        type_ignores=[],
    )
    exec(compile(ast.fix_missing_locations(module), str(source), 'exec'), namespace)
    selector = namespace['Selector']()
    selector.entries = [(str(i), 'synthetic-' + str(i)) for i in range(80)]
    selector.stride = 200
    selector.height = 100
    selector._anchor_extent = 80 * 200 - 100
    selector.scroll_y = 1 - (40 * 200 + 2) / selector._anchor_extent
    expected = selector.viewport_anchor()
    assert expected[0] == 'synthetic-40' and abs(expected[1] - 2) < 1e-8
    # Kivy sets the new parent size before the deferred geometry callback.
    # The normalized scroll value still belongs to the last rendered extent.
    selector.height = 420
    during_resize = selector.viewport_anchor()
    assert (
        during_resize[0] == expected[0] and abs(during_resize[1] - expected[1]) < 1e-8
    )
    selector.stride = 250
    selector.restore_anchor(expected)
    after = selector.viewport_anchor()
    assert after[0] == expected[0] and abs(after[1] - expected[1]) < 1e-8
