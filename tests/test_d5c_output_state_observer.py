"""The new endpoint waits for complete state AND actual swap return."""

from nte_gear_optimizer_app.output_state_observer import OutputStateObserver


class Window:
    def __init__(self, clock):
        self.events = {}
        self.clock = clock
        self.swaps = 0

    def flip(self):
        self.clock[0] += 0.003
        self.swaps += 1
        return 'original swap'

    def bind(self, **events):
        self.events.update(events)

    def unbind(self, **events):
        for key in events:
            self.events.pop(key, None)


def test_preview_and_next_frame_do_not_count_as_complete_output():
    clock = [1.0]
    window = Window(clock)
    events = []
    observer = OutputStateObserver(
        window, lambda event, **data: events.append((event, data)), lambda: clock[0]
    )
    observer.touch()
    state = {'board': False, 'row': False}
    observer.arm('place', lambda: state['board'] and state['row'])
    observer.draw()
    window.flip()
    assert not events
    state['board'] = True
    window.flip()
    assert not events
    state['row'] = True
    window.flip()
    assert window.swaps == 3 and len(events) == 1
    event, data = events[0]
    assert data['status'] == 'OBSERVED'
    assert abs(data['duration_ms'] - 9) < 1e-8
    assert data['endpoint'] == 'matching_window_swap_return_proxy_not_physical_display'
    assert all(key not in data for key in ('id', 'name', 'item_id', 'values'))
    window.flip()
    assert len(events) == 1
    observer.close()
    assert not window.events


def test_missing_or_broken_observation_never_blocks_swap_or_becomes_pass():
    clock = [1.0]
    window = Window(clock)
    events = []
    observer = OutputStateObserver(
        window, lambda event, **data: events.append((event, data)), lambda: clock[0]
    )
    observer.arm('remove', lambda: False)
    clock[0] += 2
    assert window.flip() == 'original swap'
    assert events[0][0] == 'console_output_unverified' and observer.pending is None

    def broken():
        raise ValueError('synthetic observer fault')

    observer.arm('place', broken)
    assert window.flip() == 'original swap'
    observer.cancel()
    assert observer.pending is None
