"""The real diagnostic wrapper must survive the existing weak Clock hook."""

import ast
import json
from pathlib import Path
from types import SimpleNamespace
from nte_gear_optimizer_app.frame_runtime_hooks import TimedCallback


def test_real_diagnostic_patch_keeps_bound_method_identity(tmp_path):
    source = (
        Path(__file__).parents[1] / 'ci/phase2d4/d5_console_low_window_diagnostic.py'
    )
    tree = ast.parse(source.read_text(encoding='utf-8'))
    patch = next(
        ast.literal_eval(n.value)
        for n in tree.body
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == 'patch' for t in n.targets)
    )
    calls = []

    class FixedConsoleProbe:
        def __init__(self):
            self.actions = (x for x in [1])

        def advance(self, dt):
            calls.append(dt)

        def tap_point(self, x, y):
            yield (x, y)

    class Attribution:
        def name_id(self, name):
            return 0

        def recording(self):
            return False

    scope = {
        '__name__': '_d5_ci_diagnostic_test',
        'FixedConsoleProbe': FixedConsoleProbe,
        'json': json,
        'Window': SimpleNamespace(size=(412, 500), width=412, height=500),
        'Path': lambda name: tmp_path / Path(name).name,
    }
    exec(compile(patch, 'actual-diagnostic-wrapper', 'exec'), scope)
    app = scope['app']
    p = Attribution()
    callback = TimedCallback(app.advance, p)
    callback(0.25)
    assert calls == [0.25]
    assert json.loads((tmp_path / 'ADVANCE.jsonl').read_text(encoding='utf-8'))[
        'window'
    ] == [412, 500]

    assert list(app.tap_point(20, 30)) == [(20, 30)]
    import pytest

    with pytest.raises(AssertionError, match='CI_POINTER_OUTSIDE_CLIENT'):
        list(app.tap_point(20, -1))
