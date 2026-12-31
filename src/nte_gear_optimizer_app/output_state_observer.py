"""Additional output proxy, never a physical-display timestamp or UI gate."""

from time import perf_counter


_RECENT_TOUCH = object()


class OutputStateObserver:
    def __init__(self, window, emit, clock=perf_counter):
        self.window, self.emit, self.clock = window, emit, clock
        self.last_touch = self.draw_start = self.pending = None
        self.original_flip = window.flip
        self.flip_hook = self.flip
        window.flip = self.flip_hook
        window.bind(on_touch_down=self.touch, on_draw=self.draw)

    def touch(self, *args):
        self.last_touch = self.clock()

    def draw(self, *args):
        self.draw_start = self.clock()

    def arm(
        self,
        action,
        matches,
        *,
        started=None,
        touch_started=_RECENT_TOUCH,
        operation=None,
    ):
        now = self.clock()
        if self.pending is not None:
            self._emit(
                'console_output_unverified',
                reason='SUPERSEDED_BY_NEW_ACTION',
                action=self.pending['action'],
            )
        source_touch = (
            self.last_touch
            if self.last_touch is not None and now - self.last_touch <= 3
            else None
        )
        if touch_started is not _RECENT_TOUCH:
            source_touch = touch_started
        self.pending = {
            'operation': operation or 'console_presented_state_' + action,
            'action': action,
            'matches': matches,
            'started': now if started is None else started,
            'touch': source_touch,
        }

    def flip(self, *args, **kwargs):
        pending = self.pending
        before = self.clock()
        matches = False
        if pending is not None:
            try:
                matches = bool(pending['matches']())
            except Exception:
                # Optional observation must never reject a real UI operation.
                pass
        result = self.original_flip(*args, **kwargs)
        ended = self.clock()
        if pending is not None and self.pending is pending:
            if matches:
                touch = pending['touch']
                self._emit(
                    'performance',
                    operation=pending['operation'],
                    duration_ms=(
                        ended - (touch if touch is not None else pending['started'])
                    )
                    * 1000,
                    touch_to_output_ms=(ended - touch) * 1000
                    if touch is not None
                    else None,
                    action_to_output_ms=(ended - pending['started']) * 1000,
                    draw_dispatch_ms=(before - self.draw_start) * 1000
                    if self.draw_start is not None
                    else None,
                    status='OBSERVED' if touch is not None else 'UNVERIFIED_NO_TOUCH',
                    endpoint='matching_window_swap_return_proxy_not_physical_display',
                    over_100_ms=ended
                    - (touch if touch is not None else pending['started'])
                    > 0.1,
                )
                self.pending = None
            elif ended - pending['started'] >= 2:
                self._emit(
                    'console_output_unverified',
                    reason='COMPLETE_VISIBLE_STATE_NOT_OBSERVED_WITHIN_2S',
                    action=pending['action'],
                )
                self.pending = None
        return result

    def _emit(self, *args, **kwargs):
        try:
            self.emit(*args, **kwargs)
        except Exception:
            pass

    def cancel(self):
        if self.pending is not None:
            self._emit(
                'console_output_unverified',
                reason='OBSERVATION_CANCELLED',
                action=self.pending['action'],
            )
        self.pending = None

    def close(self):
        self.cancel()
        self.window.unbind(on_touch_down=self.touch, on_draw=self.draw)
        if self.window.flip is self.flip_hook:
            self.window.flip = self.original_flip
