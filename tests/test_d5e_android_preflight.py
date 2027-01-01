"""Validate pure host-side emulator fixture dependencies without opening a UI."""

import ast, importlib
from pathlib import Path


def test_android_probe_host_imports_exist():
    source = Path(__file__).parents[1] / 'ci/phase2d5e/android.py'
    for node in ast.walk(ast.parse(source.read_text(encoding='utf-8'))):
        if (
            not isinstance(node, ast.ImportFrom)
            or not node.module
            or not node.module.startswith('nte_gear_optimizer_app')
        ):
            continue
        module = importlib.import_module(node.module)
        for alias in node.names:
            if not hasattr(module, alias.name):
                # Python's `from package import submodule` also supports modules
                # not yet loaded as attributes of their namespace package.
                assert hasattr(module, '__path__') and importlib.util.find_spec(
                    node.module + '.' + alias.name
                ), (node.module, alias.name)


def test_synthetic_modules_are_selected_without_treating_assignments_as_shapes():
    source = Path(__file__).parents[1] / 'ci/phase2d5e/android.py'
    tree = ast.parse(source.read_text(encoding='utf-8'))
    function = next(
        n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'place_one'
    )
    comprehension = next(n for n in ast.walk(function) if isinstance(n, ast.ListComp))
    assert any(
        "r['record_type'] == 'MODULE'" in ast.unparse(x)
        for x in comprehension.generators[0].ifs
    )
