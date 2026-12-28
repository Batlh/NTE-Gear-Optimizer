"""Exercise the real geometry method without importing Kivy/local UI."""

import ast
from math import ceil
from pathlib import Path
from types import SimpleNamespace


def test_custom_console_stride_is_not_replaced_by_inventory_font_measurement():
    root = Path(__file__).parents[1]
    tree = ast.parse(
        (root / 'src/nte_gear_optimizer_app/inventory_selector.py').read_text(
            encoding='utf-8'
        )
    )
    cls = next(
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == 'InventorySelector'
    )
    method = next(
        node
        for node in cls.body
        if isinstance(node, ast.FunctionDef) and node.name == '_geometry'
    )

    def forbidden_font(**kwargs):
        raise AssertionError(
            'Custom console row geometry must not invoke generic inventory font measurement'
        )

    namespace = {
        'ceil': ceil,
        'dp': lambda n: n,
        'sp': lambda n: n,
        'CoreLabel': forbidden_font,
    }
    exec(
        compile(
            ast.Module(body=[method], type_ignores=[]), '<actual_geometry>', 'exec'
        ),
        namespace,
    )
    state = SimpleNamespace(
        measure_text_geometry=False,
        geometry_active=False,
        pool_stats={'geometry_updates': 0},
        width=351.5,
        height=200,
        _text_geometry=None,
        stride=104,
        minimum_row_height=52,
        entries=(),
        pool=[],
        layout_manager=SimpleNamespace(),
        _viewport_changed=lambda **kwargs: None,
    )
    namespace['_geometry'](state)
    assert state.stride == 104
    assert state.layout_manager.size == (351.5, 200)
    assert state.pool_stats['geometry_updates'] == 1
