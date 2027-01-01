"""Bounded CI-only barrier: real Android DOWN while checked-page read is active.

Installed only after android_ci's emulator_test_only AND explicit launch guards.
The 20-second artificial hold is functional evidence, never a timing sample.
"""

import gc, threading, time
from .inventory_load_gc import ValidatedLoadGC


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
            if self.optimized:
                enter(scope)
            self.observed['gc_load_trial'] = {
                'waiting': True,
                'optimized': self.optimized,
                'before': before,
                'entered': self.snapshot(),
                'scope': 'Artificially held checked-page read; not performance evidence',
            }
            self.release.wait(20)
            self.observed['gc_load_trial'].update(
                waiting=False, released=self.release.is_set(), during=self.snapshot()
            )
            if not self.release.is_set():
                if self.optimized:
                    exit_(scope, TimeoutError, TimeoutError('CI barrier timeout'), None)
                self.observed['gc_load_trial']['after'] = self.snapshot()
                raise TimeoutError('CI load barrier was not explicitly released')
            return scope

        def exited(scope, *error):
            try:
                return (
                    False
                    if getattr(scope, '_ci_baseline', False)
                    else exit_(scope, *error)
                )
            finally:
                if getattr(scope, '_ci_trial', False):
                    self.observed['gc_load_trial']['after'] = self.snapshot()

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
