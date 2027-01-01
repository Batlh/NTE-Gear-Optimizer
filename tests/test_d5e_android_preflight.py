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


def test_level_editor_key_matches_the_actual_app_widget_registration():
    root = Path(__file__).parents[1]
    app = ast.parse(
        (root / 'src/nte_gear_optimizer_app/app.py').read_text(encoding='utf-8')
    )
    actual = {
        n.args[0].value + ':' + n.args[1].value
        for n in ast.walk(app)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.func.attr == 'text_input'
        and len(n.args) >= 2
        and all(
            isinstance(a, ast.Constant) and isinstance(a.value, str) for a in n.args[:2]
        )
    }
    probe = ast.parse((root / 'ci/phase2d5e/android.py').read_text(encoding='utf-8'))
    keys = [
        n.value.value
        for n in ast.walk(probe)
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == 'key' for t in n.targets)
        and isinstance(n.value, ast.Constant)
        and isinstance(n.value.value, str)
        and ':' in n.value.value
    ]
    assert keys and all(key in actual for key in keys), (keys, sorted(actual))


def test_visible_row_helper_returns_point_and_state_not_two_coordinates():
    root = Path(__file__).parents[1]
    tree = ast.parse((root / 'tools/d1_console_android.py').read_text(encoding='utf-8'))
    helper = next(
        n
        for n in tree.body
        if isinstance(n, ast.FunctionDef) and n.name == 'visible_list_point'
    )
    returned = [n.value for n in ast.walk(helper) if isinstance(n, ast.Return)]
    assert len(returned) == 1 and isinstance(returned[0], ast.Tuple)
    assert ast.unparse(returned[0]) == '(point(clipped, state), state)'
    probe = ast.parse((root / 'ci/phase2d5e/android.py').read_text(encoding='utf-8'))
    assignment = next(
        n
        for n in ast.walk(probe)
        if isinstance(n, ast.Assign)
        and isinstance(n.value, ast.Call)
        and isinstance(n.value.func, ast.Name)
        and n.value.func.id == 'visible_point'
    )
    assert ast.unparse(assignment.targets[0]) == '(start, s)'


def test_android_oracle_compares_labels_by_record_identifier():
    from types import SimpleNamespace

    root = Path(__file__).parents[1]
    tree = ast.parse((root / 'ci/phase2d5e/android.py').read_text(encoding='utf-8'))
    function = next(
        n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'oracle'
    )
    state = {
        'console': {
            'plan': {'placements': []},
            'selected': None,
            'rows': [{'id': 'synthetic', 'name': 'Expected row'}],
        },
        'console_drawn': {
            'rows': [{'id': 'synthetic', 'parts': {'title': 'Expected row'}}],
            'footer': 'Geleert',
        },
    }
    scope = {
        'ui': SimpleNamespace(fresh=lambda: state),
        'C': SimpleNamespace(module_rows=lambda *args: []),
        'records': [],
        'catalog': {},
        'uncached': lambda *args: (
            [('Expected row', 'synthetic')],
            {'synthetic': {'title': 'Expected row'}},
        ),
        'card_parts': lambda card: card,
        'checks': [],
        'capture': lambda name: None,
    }
    exec(
        compile(
            ast.Module(body=[function], type_ignores=[]), '<android-oracle>', 'exec'
        ),
        scope,
    )
    scope['oracle']('CLEARED_FIXTURE')
    assert scope['checks'][0]['status'] == 'PASS'
