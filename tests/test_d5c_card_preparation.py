"""Real cache readiness, bounded slices, pause/reload and on-demand completion."""

from nte_gear_optimizer_app.card_preparation import CardPreparation


class Event:
    def __init__(self, callback):
        self.callback, self.cancelled = callback, False

    def cancel(self):
        self.cancelled = True


class Clock:
    def __init__(self):
        self.queue = []

    def schedule_once(self, callback, delay):
        event = Event(callback)
        self.queue.append(event)
        return event

    def tick(self):
        event = self.queue.pop(0)
        if not event.cancelled:
            event.callback(0)


class Index:
    def __init__(self):
        self.cache = set()
        self.calls = []

    def is_cached(self, record, catalog, *, language):
        return (record['id'], language) in self.cache

    def get(self, record, catalog, *, language):
        self.calls.append(record['id'])
        self.cache.add((record['id'], language))


def test_slices_pause_for_gestures_and_never_omit_or_duplicate_records():
    clock, index = Clock(), Index()
    busy = [False]
    events = []
    prep = CardPreparation(
        clock,
        lambda: busy[0],
        index,
        lambda event, **data: events.append(data),
        now=lambda: 0,
    )
    records = [{'id': i, 'record_type': 'MODULE'} for i in range(2000)]
    prep.start(records, {}, 'de')
    clock.tick()
    assert len(index.calls) == 64 and prep.snapshot()['pending'] == 1936
    busy[0] = True
    clock.tick()
    assert len(index.calls) == 64
    # A user opens a filtered list immediately; required cards become ready
    # on demand and are not prepared again by the idle job.
    for r in records[100:120]:
        index.get(r, {}, language='de')
    assert prep.snapshot()['pending'] == 1916
    busy[0] = False
    while clock.queue:
        clock.tick()
    assert prep.snapshot()['pending'] == 0 and prep.cursor == 2000
    assert len(index.calls) == 2000 and len(set(index.calls)) == 2000
    assert events[-1]['reason'] == 'FINISHED'


def test_reload_and_background_cancel_old_generation_without_blocking_ui():
    clock, index = Clock(), Index()
    events = []
    prep = CardPreparation(
        clock,
        lambda: False,
        index,
        lambda event, **data: events.append(data),
        now=lambda: 0,
    )
    prep.start([{'id': i, 'record_type': 'MODULE'} for i in range(700)], {}, 'de')
    clock.tick()
    prep.cancel('BACKGROUND')
    before = list(index.calls)
    while clock.queue:
        clock.tick()
    assert index.calls == before and events[-1]['reason'] == 'BACKGROUND'
    prep.start([{'id': 2001, 'record_type': 'MODULE'}], {}, 'en')
    while clock.queue:
        clock.tick()
    assert index.calls[-1] == 2001 and prep.snapshot()['pending'] == 0
