from contextlib import contextmanager
from types import SimpleNamespace

from nte_gear_optimizer_app.result_warmup import ResultTextureWarmup, prepare_textures


class Node:
    def __init__(self, children=(), texture=None):
        self.children = list(children)
        self.texture = texture

    def walk(self):
        yield self
        for child in self.children:
            yield from child.walk()


class Texture:
    def __init__(self, guard, number, failure=False):
        self.id = 0
        self.guard, self.number, self.failure, self.calls = guard, number, failure, 0

    def bind(self):
        assert self.guard['active'], 'GL work outside binding guard'
        self.calls += 1
        if self.failure:
            raise RuntimeError('GL unavailable')
        self.id = self.number


def binding_guard():
    state = {'active': False, 'restored': False}

    @contextmanager
    def guard():
        state['active'] = True
        try:
            yield
        finally:
            state['active'] = False
            state['restored'] = True

    return state, guard


def test_hidden_widgets_and_region_owners_are_prepared_once_without_canvas_changes():
    state, guard = binding_guard()
    visible, hidden = Texture(state, 105), Texture(state, 106)
    # No visibility filter: this card's texture would otherwise first bind
    # when scrolling. Region storage is the same actual hidden texture.
    owner_region = SimpleNamespace(owner=hidden)
    body = Node(
        [Node(texture=visible), Node(texture=hidden), Node(texture=owner_region)]
    )
    before = tuple(body.children)
    result = prepare_textures(body, guard)
    assert result['status'] == 'PREPARED' and result['textures'] == 2
    assert visible.calls == hidden.calls == 1
    assert [r['after'] for r in result['first_allocations']] == [105, 106]
    assert tuple(body.children) == before and state['restored']


def test_pending_layout_never_allocates_textures_prematurely():
    state, guard = binding_guard()
    texture = Texture(state, 10)
    body = Node([Node(texture=texture)])
    body._trigger_layout = SimpleNamespace(is_triggered=True)
    assert prepare_textures(body, guard)['status'] == 'WAITING_FOR_LAYOUT'
    assert texture.calls == 0 and not state['active']


class Event:
    def __init__(self, callback):
        self.callback, self.cancelled = callback, False

    def cancel(self):
        self.cancelled = True


class Clock:
    def __init__(self):
        self.events = []

    def schedule_once(self, callback, delay):
        event = Event(callback)
        self.events.append(event)
        return event

    def next(self):
        event = self.events.pop(0)
        if not event.cancelled:
            event.callback(0)
        return event


def controller(prepare):
    clock, busy, current, events = Clock(), [False], [True], []
    warm = ResultTextureWarmup(
        clock,
        lambda: busy[0],
        lambda body: current[0],
        lambda *args, **kw: events.append((args, kw)),
        prepare=prepare,
    )
    return warm, clock, busy, current, events


def test_contact_and_gesture_defer_without_any_preparation_and_run_afterwards():
    prepared = []
    warm, clock, busy, current, events = controller(
        lambda body: prepared.append(body) or {'status': 'PREPARED'}
    )
    body = Node()
    busy[0] = True
    warm.request(body)
    clock.next()
    assert not prepared and warm.last['status'] == 'DEFERRED_ACTIVE_CONTACT_OR_GESTURE'
    busy[0] = False
    clock.next()
    assert prepared == [body] and warm.last['outside_gesture']
    assert warm.last['status'] == 'PREPARED' and any(
        a == ('performance',) for a, _ in events
    )


def test_superseded_request_and_page_change_cannot_warm_an_old_page():
    prepared = []
    warm, clock, busy, current, events = controller(
        lambda body: prepared.append(body) or {'status': 'PREPARED'}
    )
    old, new = Node(), Node()
    warm.request(old)
    stale = clock.events[0]
    warm.request(new)
    stale.callback(0)
    assert not prepared
    clock.next()
    clock.next()
    assert prepared == [new]
    warm.request(new)
    current[0] = False
    clock.next()
    assert prepared == [new] and warm.last['status'] == 'STALE_PAGE'


def test_layout_retries_are_bounded_and_do_not_claim_success():
    warm, clock, busy, current, events = controller(
        lambda body: {'status': 'WAITING_FOR_LAYOUT'}
    )
    body = Node()
    warm.request(body)
    for _ in range(10):
        clock.next()
    assert not clock.events and warm.last['status'] == 'UNVERIFIED_LAYOUT_NOT_SETTLED'


def test_preparation_failure_restores_binding_and_reports_unverified():
    state, guard = binding_guard()
    body = Node([Node(texture=Texture(state, 9, failure=True))])
    warm, clock, busy, current, events = controller(
        lambda body: prepare_textures(body, guard)
    )
    warm.request(body)
    clock.next()
    assert state['restored'] and not state['active']
    assert warm.last['status'] == 'UNVERIFIED_PREWARM_FAILED'
    assert warm.last['error'] == 'RuntimeError'


def test_background_cancellation_prevents_queued_gl_work():
    prepared = []
    warm, clock, busy, current, events = controller(
        lambda body: prepared.append(body) or {'status': 'PREPARED'}
    )
    body = Node()
    warm.request(body)
    stale = clock.events[0]
    warm.cancel('BACKGROUND')
    stale.callback(0)
    assert not prepared and warm.last['status'] == 'BACKGROUND'


def test_existing_canvas_textures_are_visited_without_creating_before_after_groups():
    state, guard = binding_guard()
    texture = Texture(state, 11)

    class Canvas:
        def __init__(self):
            self.children = [Node(texture=texture)]

        @property
        def before(self):
            raise AssertionError('Do not create a before group')

        @property
        def after(self):
            raise AssertionError('Do not create an after group')

    body = Node()
    body.canvas = Canvas()
    original = tuple(body.canvas.children)
    result = prepare_textures(body, guard)
    assert result['status'] == 'PREPARED' and result['textures'] == 1
    assert texture.calls == 1 and tuple(body.canvas.children) == original
