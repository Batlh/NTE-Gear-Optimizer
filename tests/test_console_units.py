"""Exercise actual presentation helper without starting Kivy."""

import ast
from pathlib import Path


def test_units_are_human_readable_without_changing_internal_values():
    tree = ast.parse(
        (
            Path(__file__).parents[1] / 'src/nte_gear_optimizer_app/console_menu.py'
        ).read_text(encoding='utf-8')
    )
    function = next(
        n
        for n in tree.body
        if isinstance(n, ast.FunctionDef) and n.name == 'unit_label'
    )
    ns = {}
    exec(
        compile(
            ast.Module(body=[function], type_ignores=[]),
            'actual_console_unit_label',
            'exec',
        ),
        ns,
    )
    label = ns['unit_label']
    assert label('FLAT') == 'fest'
    assert label('PERCENT_POINTS') == '%'
    assert label(None) == 'Einheit unbekannt'
    assert label('UNKNOWN_UNIT') == 'Einheit unbekannt'
