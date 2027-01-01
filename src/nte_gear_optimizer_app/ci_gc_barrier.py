"""Bounded CI-only barrier: real Android DOWN while checked-page read is active.

Installed only after android_ci's emulator_test_only AND explicit launch guards.
The 20-second artificial hold is functional evidence, never a timing sample.
"""

import gc, threading, time
from types import BuiltinFunctionType
from .inventory_load_gc import ValidatedLoadGC


class ScopeGCAudit:
    """Forward real APIs and record only mutations requested by this scope.

    A global frozen-object count can shrink by refcounting between independent
    process samples. Direct invocation evidence distinguishes that from a load
    scope thawing, refreezing or changing another owner's collection policy.
    """

    MUTATORS = frozenset(
        ('freeze', 'unfreeze', 'enable', 'disable', 'set_threshold', 'collect')
    )

    def __init__(self, api):
        self.api = api
        self.calls = []
        self.reads = []
        self.real_gc_api = api is gc

    def state(self):
        return {
            'enabled': self.api.isenabled(),
            'threshold': list(self.api.get_threshold()),
            'frozen_objects': self.api.get_freeze_count(),
        }

    def __getattr__(self, name):
        method = getattr(self.api, name)
        if name in ('get_threshold', 'isenabled', 'get_freeze_count'):

            def read(*args, **kwargs):
                value = method(*args, **kwargs)
                self.reads.append(
                    {
                        'operation': name,
                        'thread': threading.get_ident(),
                        'real_builtin': isinstance(method, BuiltinFunctionType),
                        'module': getattr(method, '__module__', None),
                        'value': list(value) if isinstance(value, tuple) else value,
                    }
                )
                return value

            return read
        if name not in self.MUTATORS:
            return method

        def mutate(*args, **kwargs):
            event = {
                'operation': name,
                'real_builtin': isinstance(method, BuiltinFunctionType),
                'module': getattr(method, '__module__', None),
                'args': list(args),
                'kwargs': kwargs,
                'thread': threading.get_ident(),
                'before': self.state(),
            }
            self.calls.append(event)
            try:
                return method(*args, **kwargs)
            except BaseException as error:
                event['error'] = type(error).__name__
                raise
            finally:
                event['after'] = self.state()

        return mutate


class CheckedLoadTrial:
    def __init__(self, app, observed):
        self.app, self.observed = app, observed
        self.release = threading.Event()
        self.armed = False
        self.optimized = True
        enter, exit_ = ValidatedLoadGC.__enter__, ValidatedLoadGC.__exit__

        def entered(scope):
            if not self.armed:
                return enter(scope)
            self.armed = False
            scope._ci_trial = True
            scope._ci_baseline = not self.optimized
            before = self.snapshot()
            scope._ci_api_original = scope.api
            scope._ci_api_audit = ScopeGCAudit(scope.api)
            scope.api = scope._ci_api_audit
            try:
                # Android compiles optimized bytecode: never put an observed
                # API call inside assert, which -O removes completely.
                threshold = list(scope.api.get_threshold())
                if threshold != before['threshold']:
                    raise AssertionError('GC threshold changed before scope entry')
                if self.optimized:
                    enter(scope)
            except BaseException:
                scope.api = scope._ci_api_original
                raise
            self.observed['gc_load_trial'] = {
                'waiting': True,
                'optimized': self.optimized,
                'before': before,
                'entered': self.snapshot(),
                'scope_entered': {'owned': scope.owned, 'promoted': scope.promoted},
                'scope_api_events': scope._ci_api_audit.calls,
                'scope_api_reads': scope._ci_api_audit.reads,
                'scope_api_real': scope._ci_api_audit.real_gc_api,
                'scope_trace_complete': False,
                'scope': 'Artificially held checked-page read; not performance evidence',
            }
            self.release.wait(20)
            self.observed['gc_load_trial'].update(
                waiting=False, released=self.release.is_set(), during=self.snapshot()
            )
            if not self.release.is_set():
                try:
                    if self.optimized:
                        exit_(
                            scope,
                            TimeoutError,
                            TimeoutError('CI barrier timeout'),
                            None,
                        )
                finally:
                    finished(scope)
                raise TimeoutError('CI load barrier was not explicitly released')
            return scope

        def finished(scope):
            try:
                self.observed['gc_load_trial']['after'] = self.snapshot()
                self.observed['gc_load_trial']['scope_after'] = {
                    'owned': scope.owned,
                    'promoted': scope.promoted,
                }
            finally:
                scope.api = scope._ci_api_original
            self.observed['gc_load_trial']['scope_trace_complete'] = True

        def exited(scope, *error):
            try:
                return (
                    False
                    if getattr(scope, '_ci_baseline', False)
                    else exit_(scope, *error)
                )
            finally:
                if getattr(scope, '_ci_trial', False):
                    finished(scope)

        ValidatedLoadGC.__enter__, ValidatedLoadGC.__exit__ = entered, exited

    def snapshot(self):
        policy = self.app.debug.gc_policy
        return {
            'enabled': gc.isenabled(),
            'threshold': list(gc.get_threshold()),
            'frozen_objects': gc.get_freeze_count(),
            'mode': policy.mode,
            'pause_owned': policy.pause_owned,
            'freeze_owned': policy.freeze_owned,
            'deferred_gestures': policy.deferred_gestures,
            'idle_collections': policy.idle_collections,
            'freeze_calls': policy.freeze_calls,
        }

    def arm(self, optimized):
        assert not self.app.inventory_menu.loading
        assert self.app.inventory_menu.store is None
        self.release.clear()
        self.optimized = optimized
        self.armed = True
        self.observed['gc_load_trial'] = {'armed': True, 'optimized': optimized}
