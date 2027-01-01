"""Actual API forwarding and causal foreign-GC proof, without local UI."""

import ast
import json
from pathlib import Path
import subprocess
import sys

import pytest

from nte_gear_optimizer_app.ci_gc_barrier import ScopeGCAudit


class API:
    def __init__(self):
        self.enabled = True
        self.threshold = (2000, 10, 0)
        self.frozen = 20
        self.forwarded = []

    def isenabled(self):
        return self.enabled

    def get_threshold(self):
        return self.threshold

    def get_freeze_count(self):
        return self.frozen

    def set_threshold(self, *value):
        self.forwarded.append(('set_threshold', value))
        self.threshold = value

    def freeze(self):
        self.forwarded.append(('freeze', ()))
        self.frozen = 20

    def unfreeze(self):
        self.forwarded.append(('unfreeze', ()))
        self.frozen = 0


def test_real_delegate_records_even_net_zero_mutation():
    api = API()
    audit = ScopeGCAudit(api)
    assert audit.get_threshold() == api.threshold
    audit.set_threshold(*api.threshold)
    assert api.forwarded == [('set_threshold', (2000, 10, 0))]
    assert len(audit.calls) == 1
    assert audit.calls[0]['before'] == audit.calls[0]['after']
    assert audit.calls[0]['operation'] == 'set_threshold'
    assert audit.reads[0]['operation'] == 'get_threshold'
    assert audit.real_gc_api is False


def test_thaw_and_refreeze_are_observed_even_with_same_final_count():
    api = API()
    audit = ScopeGCAudit(api)
    audit.unfreeze()
    audit.freeze()
    assert api.frozen == 20
    assert [v['operation'] for v in audit.calls] == ['unfreeze', 'freeze']
    assert audit.calls[0]['after']['frozen_objects'] == 0


def test_failed_real_call_is_recorded_and_propagated():
    api = API()

    def fail(*args):
        raise RuntimeError('synthetic API failure')

    api.set_threshold = fail
    audit = ScopeGCAudit(api)
    with pytest.raises(RuntimeError, match='synthetic API failure'):
        audit.set_threshold(0, 10, 0)
    assert audit.calls[0]['error'] == 'RuntimeError'
    assert audit.calls[0]['before'] == audit.calls[0]['after']


def test_load_scope_does_not_bypass_injected_gc_api():
    root = Path(__file__).parents[1]
    tree = ast.parse(
        (root / 'src/nte_gear_optimizer_app/inventory_load_gc.py').read_text(
            encoding='utf-8'
        )
    )
    methods = ScopeGCAudit.MUTATORS
    found = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in methods
        ):
            found.append(node.func.attr)
            receiver = node.func.value
            assert isinstance(receiver, ast.Attribute) and receiver.attr == 'api'
            assert isinstance(receiver.value, ast.Name) and receiver.value.id == 'self'
    assert {'set_threshold', 'freeze', 'unfreeze'} <= set(found)


def test_real_cpython_frozen_population_can_shrink_without_gc_mutator():
    program = """import gc,json,weakref
class Foreign:
    __slots__=('__weakref__',)
gc.collect()
obj=Foreign()
reference=weakref.ref(obj)
gc.freeze()
before=gc.get_freeze_count()
del obj
after=gc.get_freeze_count()
assert reference() is None
assert after==before-1
gc.unfreeze()
print(json.dumps({'delta':after-before}))
"""
    result = subprocess.run(
        [sys.executable, '-I', '-c', program],
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(result.stdout)['delta'] == -1


def test_actual_scope_foreign_skip_has_real_getter_witness_and_no_mutator():
    root = Path(__file__).parents[1]
    program = """import gc,json,sys
from types import SimpleNamespace
sys.path.insert(0, sys.argv[1])
from nte_gear_optimizer_app.ci_gc_barrier import ScopeGCAudit
from nte_gear_optimizer_app.inventory_load_gc import ValidatedLoadGC
gc.collect()
gc.freeze()
api=ScopeGCAudit(gc)
policy=SimpleNamespace(mode='BOTH',closed=False,requested=None,pause_owned=False,freeze_owned=True,pending_cleanup=False)
scope=ValidatedLoadGC(policy=policy,api=api)
with scope:
    assert not scope.owned
assert not scope.promoted and not scope.owned
assert api.real_gc_api and api.calls==[]
assert {r['operation'] for r in api.reads}=={'get_threshold','isenabled','get_freeze_count'}
assert all(r['real_builtin'] and r['module']=='gc' for r in api.reads)
gc.unfreeze()
print(json.dumps({'calls':api.calls,'reads':api.reads}))
"""
    result = subprocess.run(
        [sys.executable, '-I', '-c', program, str(root / 'src')],
        capture_output=True,
        text=True,
        check=True,
    )
    observed = json.loads(result.stdout)
    assert observed['calls'] == [] and len(observed['reads']) == 3


def controller(monkeypatch):
    from types import SimpleNamespace
    from nte_gear_optimizer_app.ci_gc_barrier import CheckedLoadTrial
    from nte_gear_optimizer_app.inventory_load_gc import ValidatedLoadGC

    # Register original methods for unconditional pytest restoration.
    monkeypatch.setattr(ValidatedLoadGC, '__enter__', ValidatedLoadGC.__enter__)
    monkeypatch.setattr(ValidatedLoadGC, '__exit__', ValidatedLoadGC.__exit__)
    policy = SimpleNamespace(
        mode='BASE',
        pause_owned=False,
        freeze_owned=False,
        deferred_gestures=0,
        idle_collections=0,
        freeze_calls=0,
        closed=False,
        requested=None,
        pending_cleanup=False,
    )
    app = SimpleNamespace(debug=SimpleNamespace(gc_policy=policy))
    observed = {}
    trial = CheckedLoadTrial(app, observed)
    trial.armed = True
    return trial, observed, policy


def test_observer_restores_delegate_when_getter_fails(monkeypatch):
    from nte_gear_optimizer_app.inventory_load_gc import ValidatedLoadGC

    trial, observed, policy = controller(monkeypatch)
    api = API()

    def fail():
        raise RuntimeError('synthetic getter failure')

    api.get_threshold = fail
    scope = ValidatedLoadGC(policy=policy, api=api)
    with pytest.raises(RuntimeError, match='synthetic getter failure'):
        scope.__enter__()
    assert scope.api is api


def test_observer_restores_delegate_and_threshold_after_timeout(monkeypatch):
    import gc
    from types import SimpleNamespace
    from nte_gear_optimizer_app.inventory_load_gc import ValidatedLoadGC

    trial, observed, policy = controller(monkeypatch)
    trial.release = SimpleNamespace(wait=lambda seconds: None, is_set=lambda: False)
    api = API()
    api.threshold = gc.get_threshold()
    api.frozen = 0
    original = api.threshold
    scope = ValidatedLoadGC(policy=policy, api=api)
    with pytest.raises(TimeoutError, match='not explicitly released'):
        scope.__enter__()
    assert scope.api is api and api.threshold == original and not scope.owned
    assert observed['gc_load_trial']['scope_trace_complete'] is True
    assert observed['gc_load_trial']['scope_after']['owned'] is False


@pytest.mark.parametrize('mode', ['BASE', 'FREEZE', 'DEFER', 'BOTH'])
def test_comparator_accepts_owned_base_deferral_but_preserves_foreign_threshold(mode):
    from copy import deepcopy

    root = Path(__file__).parents[1]
    tree = ast.parse((root / 'ci/phase2d5e/android.py').read_text(encoding='utf-8'))
    function = next(
        n
        for n in tree.body
        if isinstance(n, ast.FunctionDef) and n.name == 'check_trial_pair'
    )
    namespace = {}
    exec(
        compile(
            ast.Module(body=[function], type_ignores=[]), '<gc-pair-contract>', 'exec'
        ),
        namespace,
    )
    frozen = mode in ('FREEZE', 'BOTH')
    phase = dict(
        enabled=True,
        threshold=[2000, 10, 0],
        mode=mode,
        pause_owned=False,
        freeze_owned=frozen,
        deferred_gestures=0,
        idle_collections=1,
        freeze_calls=int(frozen),
        frozen_objects=100 if frozen else 0,
    )
    pair = []
    for optimized in (False, True):
        owned = optimized and mode == 'BASE'
        trial = dict(
            before=deepcopy(phase),
            during=deepcopy(phase),
            after=deepcopy(phase),
            optimized=optimized,
            scope_trace_complete=True,
            scope_api_real=True,
            scope_entered={'owned': owned, 'promoted': False},
            scope_after={'owned': False, 'promoted': owned},
            scope_api_reads=[
                {'operation': name, 'real_builtin': True, 'module': 'gc', 'thread': 1}
                for name in ['get_threshold', 'isenabled', 'get_freeze_count']
            ],
            scope_api_events=[],
        )
        if owned:
            trial['during']['threshold'] = [0, 10, 0]
            trial['scope_api_events'] = [
                {'operation': name, 'real_builtin': True, 'module': 'gc'}
                for name in ['set_threshold', 'freeze', 'unfreeze', 'set_threshold']
            ]
        trial['after_touch_release'] = dict(
            phase, automatic_gc_paused=False, automatic_gc_enabled=True
        )
        pair.append(trial)
    compare = namespace['check_trial_pair']
    assert compare(pair)
    bad = deepcopy(pair)
    bad[1]['after']['threshold'] = [0, 10, 0]
    with pytest.raises(AssertionError, match='not preserved or restored'):
        compare(bad)
    bad = deepcopy(pair)
    bad[1]['during']['threshold'] = [123, 10, 0]
    with pytest.raises(AssertionError):
        compare(bad)


@pytest.mark.parametrize('optimization', [0, 1, 2])
def test_baseline_getter_witness_survives_android_optimized_bytecode(optimization):
    import gc
    from types import SimpleNamespace
    from nte_gear_optimizer_app.inventory_load_gc import ValidatedLoadGC

    root = Path(__file__).parents[1]
    source = (root / 'src/nte_gear_optimizer_app/ci_gc_barrier.py').read_text(
        encoding='utf-8'
    )
    namespace = {
        '__name__': 'nte_gear_optimizer_app.ci_gc_barrier_probe',
        '__package__': 'nte_gear_optimizer_app',
    }
    exec(
        compile(source, '<android-optimized-observer>', 'exec', optimize=optimization),
        namespace,
    )
    original_enter, original_exit = ValidatedLoadGC.__enter__, ValidatedLoadGC.__exit__
    policy = SimpleNamespace(
        mode='BASE',
        pause_owned=False,
        freeze_owned=False,
        deferred_gestures=0,
        idle_collections=0,
        freeze_calls=0,
    )
    observed = {}
    try:
        trial = namespace['CheckedLoadTrial'](
            SimpleNamespace(debug=SimpleNamespace(gc_policy=policy)), observed
        )
        trial.optimized = False
        trial.armed = True
        trial.release.set()
        scope = ValidatedLoadGC(api=gc)
        with scope:
            pass
        evidence = observed['gc_load_trial']
        assert evidence['scope_trace_complete'] is True
        assert evidence['scope_api_real'] is True
        assert evidence['scope_api_events'] == []
        assert evidence['scope_api_reads']
        assert all(
            r['real_builtin'] and r['module'] == 'gc'
            for r in evidence['scope_api_reads']
        )
        assert {r['operation'] for r in evidence['scope_api_reads']} == {
            'get_threshold'
        }
        assert scope.api is gc
    finally:
        ValidatedLoadGC.__enter__, ValidatedLoadGC.__exit__ = (
            original_enter,
            original_exit,
        )
