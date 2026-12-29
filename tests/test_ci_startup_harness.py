"""Pure wall-clock proof; no native app, focus change or browser."""

import ast
from pathlib import Path
from types import SimpleNamespace


def test_actual_harness_gives_ten_wall_seconds_and_never_forces_a_frame():
    source = Path(__file__).parents[1] / 'tools/a3_desktop_fields.py'
    cls = next(
        n
        for n in ast.parse(source.read_text(encoding='utf-8')).body
        if isinstance(n, ast.ClassDef) and n.name == 'FieldProbe'
    )
    method = next(
        n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == 'on_start'
    )
    now = [100.0]
    bindings = {}
    scheduled = []
    scope = {
        '__name__': '_d5_ci_startup_harness',
        'Window': SimpleNamespace(
            bind=lambda **kw: bindings.update(kw),
            unbind=lambda **kw: [bindings.pop(k, None) for k in kw],
        ),
        'Clock': SimpleNamespace(
            schedule_once=lambda cb, delay: scheduled.append((cb, delay))
        ),
        'time': SimpleNamespace(perf_counter=lambda: now[0]),
    }
    exec(
        compile(ast.Module(body=[method], type_ignores=[]), str(source), 'exec'), scope
    )
    finished = []
    owner = SimpleNamespace(
        scenarios=lambda: iter([]),
        advance=lambda dt: None,
        finish=lambda: finished.append(True),
    )
    assert scope['on_start'].__module__ == '_d5_ci_startup_harness'
    scope['on_start'](owner)
    deadline, delay = scheduled.pop()
    assert delay == 10
    now[0] = 100.11
    deadline(0)
    assert owner.result['status'] == 'PENDING' and not finished
    callback, remaining = scheduled.pop()
    assert abs(remaining - 9.89) < 1e-8
    now[0] = 110.01
    callback(0)
    assert owner.result == {
        'status': 'FAIL',
        'reason': 'NO_INITIAL_WINDOW_FLIP',
    } and finished == [True]
