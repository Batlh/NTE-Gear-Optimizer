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


def test_unattached_target_above_view_scrolls_up_using_bound_order(tmp_path):
    from types import SimpleNamespace
    import json

    root = Path(__file__).parents[1]
    tree = ast.parse((root / 'tools/d1_console_android.py').read_text(encoding='utf-8'))
    function = next(
        n
        for n in tree.body
        if isinstance(n, ast.FunctionDef) and n.name == 'visible_list_point'
    )
    before = {
        'console': {
            'list': [0, 0, 100, 100],
            'rows': [{'id': 'later', 'rect': [0, 0, 100, 100]}],
        }
    }
    after = {
        'console': {
            'list': [0, 0, 100, 100],
            'rows': [{'id': 'target', 'rect': [0, 0, 100, 100]}],
        }
    }
    swipes = []
    scope = {
        'json': json,
        'point': lambda rect, state: (50, 50),
        'ui': SimpleNamespace(
            out=tmp_path,
            fresh=lambda: after if swipes else before,
            swipe=lambda view, state, reverse=False: swipes.append(reverse),
        ),
    }
    exec(
        compile(
            ast.Module(body=[function], type_ignores=[]),
            '<native-visible-point>',
            'exec',
        ),
        scope,
    )
    point, state = scope['visible_list_point'](
        'target', positions={'target': 0, 'later': 5}
    )
    assert swipes == [True] and point == (50, 50) and state == after


def test_windows_console_targets_controller_plan_button():
    root = Path(__file__).parents[1]
    tree = ast.parse(
        (root / 'ci/phase2d5e/console_windows.py').read_text(encoding='utf-8')
    )
    references = [
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.Attribute) and n.attr == 'plan_button'
    ]
    assert references and all(
        isinstance(n.value, ast.Name) and n.value.id == 'con' for n in references
    )


def test_foreign_gc_comparison_uses_real_scope_trace_not_process_population_delta():
    from copy import deepcopy
    import pytest

    root = Path(__file__).parents[1]
    tree = ast.parse((root / 'ci/phase2d5e/android.py').read_text(encoding='utf-8'))
    function = next(
        n
        for n in tree.body
        if isinstance(n, ast.FunctionDef) and n.name == 'check_trial_pair'
    )
    phase = {
        'enabled': True,
        'threshold': [2000, 10, 0],
        'mode': 'FREEZE',
        'pause_owned': False,
        'freeze_owned': True,
        'deferred_gestures': 0,
        'idle_collections': 1,
        'freeze_calls': 1,
        'frozen_objects': 76734,
    }
    trial = {
        'before': deepcopy(phase),
        'during': deepcopy(phase),
        'after': deepcopy(phase),
        'optimized': True,
        'scope_entered': {'owned': False, 'promoted': False},
        'scope_after': {'owned': False, 'promoted': False},
        'scope_api_events': [],
        'scope_api_real': True,
        'scope_trace_complete': True,
        'scope_api_reads': [
            {'operation': name, 'real_builtin': True, 'module': 'gc', 'thread': 1}
            for name in ['get_threshold', 'isenabled', 'get_freeze_count']
        ],
    }
    trial['after_touch_release'] = {
        **phase,
        'automatic_gc_paused': False,
        'automatic_gc_enabled': True,
    }
    trial['during']['frozen_objects'] -= 20
    trial['after']['frozen_objects'] -= 20
    scope = {}
    exec(
        compile(
            ast.Module(body=[function], type_ignores=[]), '<gc-pair-oracle>', 'exec'
        ),
        scope,
    )
    pair = [deepcopy(trial), deepcopy(trial)]
    assert scope['check_trial_pair'](pair)
    # Independent processes may lose different naturally refcounted objects.
    # This never excuses a mutator: even a net-zero operation must be rejected.
    pair[1]['after']['frozen_objects'] -= 3
    assert scope['check_trial_pair'](pair)
    mutations = [
        (
            'scope_api_events',
            [
                {
                    'operation': 'set_threshold',
                    'args': [2000, 10, 0],
                    'real_builtin': True,
                    'module': 'gc',
                }
            ],
        ),
        (
            'scope_api_events',
            [
                {'operation': 'unfreeze', 'real_builtin': True, 'module': 'gc'},
                {'operation': 'freeze', 'real_builtin': True, 'module': 'gc'},
            ],
        ),
        ('scope_trace_complete', False),
        ('scope_api_real', False),
        ('scope_api_reads', []),
        (
            'scope_api_reads',
            [{'operation': 'get_threshold', 'real_builtin': False, 'module': 'gc'}],
        ),
        ('scope_entered', {'owned': True, 'promoted': False}),
        ('scope_after', {'owned': False, 'promoted': True}),
    ]
    for key, value in mutations:
        bad = [deepcopy(trial), deepcopy(trial)]
        bad[1][key] = value
        with pytest.raises(AssertionError):
            scope['check_trial_pair'](bad)
    for phase_name, key, value in [
        ('after', 'freeze_calls', 2),
        ('after', 'threshold', [0, 10, 0]),
        ('during', 'enabled', False),
        ('during', 'frozen_objects', 0),
        ('after_touch_release', 'automatic_gc_enabled', False),
    ]:
        bad = [deepcopy(trial), deepcopy(trial)]
        bad[1][phase_name][key] = value
        with pytest.raises(AssertionError):
            scope['check_trial_pair'](bad)
