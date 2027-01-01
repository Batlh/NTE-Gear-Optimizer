"""Short, opt-in collection deferral for already hash-checked private pages.

Keep the enabled flag intact: GestureGCPolicy can still acquire its own pause
while this background read is active. Only the frequency threshold is changed.
No collect(), enable() or disable() and no permanent frozen generation.
API: https://docs.python.org/3.14/library/gc.html
"""

import gc


class ValidatedLoadGC:
    def __init__(self, *, policy=None, api=gc):
        self.policy, self.api = policy, api
        self.previous = self.paused = None
        self.owned = False
        self.promoted = False
        self.error = None

    def policy_available(self):
        p = self.policy
        return p is None or (
            getattr(p, 'mode', None) == 'BASE'
            and not getattr(p, 'closed', True)
            and getattr(p, 'requested', 'UNKNOWN') is None
            and not getattr(p, 'pause_owned', True)
            and not getattr(p, 'freeze_owned', True)
            and not getattr(p, 'pending_cleanup', True)
        )

    def __enter__(self):
        self.previous = self.api.get_threshold()
        if (
            not self.api.isenabled()
            or self.previous[0] == 0
            or self.api.get_freeze_count()
            or not self.policy_available()
        ):
            return self
        self.paused = (0, *self.previous[1:])
        try:
            self.api.set_threshold(*self.paused)
            self.owned = True
        except Exception as error:
            # Optional acceleration must not prevent a valid inventory load.
            self.error = type(error).__name__
        return self

    def __exit__(self, error_type, error, traceback):
        if not self.owned:
            return False
        frozen_here = False
        try:
            if (
                error_type is None
                and self.api.get_threshold() == self.paused
                and self.api.isenabled()
                and not self.api.get_freeze_count()
                and self.policy_available()
            ):
                self.api.freeze()
                frozen_here = True
                # A gesture policy that acquired its own frozen generation is
                # responsible for thawing it. Never unfreeze a foreign owner.
                if self.policy is None or not getattr(
                    self.policy, 'freeze_owned', False
                ):
                    self.api.unfreeze()
                    frozen_here = False
                    self.promoted = True
        except Exception as failure:
            self.error = type(failure).__name__
        finally:
            if frozen_here and (
                self.policy is None or not getattr(self.policy, 'freeze_owned', False)
            ):
                self.api.unfreeze()
            if self.api.get_threshold() == self.paused:
                self.api.set_threshold(*self.previous)
            self.owned = False
        return False
