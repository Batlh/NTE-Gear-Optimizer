"""Exercise actual navigation bodies without opening Kivy or a local window."""

import ast
from pathlib import Path
from types import SimpleNamespace
import pytest
from nte_gear_optimizer_app.screen_awake import ScreenAwake


@pytest.mark.parametrize('method', ['go_back', 'go_next'])
@pytest.mark.parametrize('enabled', [False, True])
def test_foreground_page_navigation_preserves_native_awake_effect(method, enabled):
    source = Path(__file__).parents[1] / 'src/nte_gear_optimizer_app/app.py'
    module = ast.parse(source.read_text(encoding='utf-8'))
    cls = next(
        node
        for node in module.body
        if isinstance(node, ast.ClassDef) and node.name == 'ComparisonApp'
    )
    body = next(
        node
        for node in cls.body
        if isinstance(node, ast.FunctionDef) and node.name == method
    )
    namespace = {}
    exec(
        compile(ast.Module(body=[body], type_ignores=[]), str(source), 'exec'),
        namespace,
    )
    effects = []
    owner = ScreenAwake(
        True, lambda callback: callback(), effects.append, lambda *a, **k: None
    )
    owner.request(enabled)
    vm = SimpleNamespace(step=1)
    vm.back = lambda: setattr(vm, 'step', vm.step - 1)
    vm.next = lambda: setattr(vm, 'step', vm.step + 1)
    changes = []
    app = SimpleNamespace(
        vm=vm,
        screen_awake=owner,
        debug=None,
        dismiss_keyboard=lambda: None,
        render=lambda: changes.append('render'),
        persist_completed_change=lambda: changes.append('save'),
    )
    before = list(effects)
    namespace[method](app)
    assert vm.step == (0 if method == 'go_back' else 2)
    assert owner.foreground is True and owner.requested is enabled
    assert owner.applied is enabled and effects == before
    assert changes == ['render', 'save']
