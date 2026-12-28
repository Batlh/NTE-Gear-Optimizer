"""Native test may not send pointer input before the initial real paint."""

import ast
from pathlib import Path
from types import SimpleNamespace


def make():
    tree = ast.parse(
        (Path(__file__).parents[1] / 'tools/a3_desktop_fields.py').read_text(
            encoding='utf-8'
        )
    )
    cls = next(
        n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'FieldProbe'
    )
    node = next(
        n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == 'on_start'
    )
    callbacks = {}
    scheduled = []
    window = SimpleNamespace(
        bind=lambda **kw: callbacks.update(kw),
        unbind=lambda **kw: [callbacks.pop(k, None) for k in kw],
    )
    clock = SimpleNamespace(
        schedule_once=lambda func, delay: scheduled.append((func, delay))
    )
    clock_time = [0.0]
    ns = {
        'Window': window,
        'Clock': clock,
        'time': SimpleNamespace(perf_counter=lambda: clock_time[0]),
    }
    exec(
        compile(ast.Module(body=[node], type_ignores=[]), 'actual_probe_start', 'exec'),
        ns,
    )
    owner = SimpleNamespace(
        scenarios=lambda: iter(()),
        advance=lambda _: None,
        finish=lambda: None,
        test_clock_time=clock_time,
    )
    ns['on_start'](owner)
    return owner, callbacks, scheduled


def test_native_actions_wait_for_real_window_flip():
    owner, callbacks, scheduled = make()
    assert not owner.initial_flip_observed and not any(
        func == owner.advance for func, _ in scheduled
    )
    callbacks['on_flip']()
    assert owner.initial_flip_observed and any(
        func == owner.advance for func, _ in scheduled
    )


def test_missing_first_flip_fails_instead_of_skipping_or_passing():
    owner, callbacks, scheduled = make()
    deadline = next(func for func, delay in scheduled if delay == 10)
    owner.test_clock_time[0] = 10.0
    deadline(10)
    assert owner.result == {'status': 'FAIL', 'reason': 'NO_INITIAL_WINDOW_FLIP'}
    assert not any(func == owner.advance for func, _ in scheduled)


def test_stale_clock_tick_never_shortens_actual_startup_wait():
    owner, callbacks, scheduled = make()
    deadline = next(func for func, delay in scheduled if delay == 10)
    deadline(1000)  # Clock dt can include work before on_start.
    assert owner.result == {'status': 'PENDING'}
    assert (
        len([1 for func, delay in scheduled if func == deadline and delay == 10]) == 2
    )
    assert not any(func == owner.advance for func, _ in scheduled)
    callbacks['on_flip']()
    assert owner.initial_flip_observed
