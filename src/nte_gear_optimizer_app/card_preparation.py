"""Optional small UI-clock slices; never waits for preparation to open a list."""

from time import perf_counter


class CardPreparation:
    def __init__(self, clock, busy, index, emit, now=perf_counter):
        self.clock, self.busy, self.index, self.emit, self.now = (
            clock,
            busy,
            index,
            emit,
            now,
        )
        self.event = None
        self.records = ()
        self.cursor = 0
        self.active_ms = 0
        self.started = None
        self.cancelled = False
        self.uncached = 0

    def start(self, records, catalog, language):
        self.cancel('RESTARTED')
        self.records = tuple(
            r for r in records if r.get('record_type') in ('MODULE', 'CARTRIDGE', 'ARK')
        )
        self.catalog, self.language = catalog, language
        self.cursor, self.active_ms, self.uncached = 0, 0, 0
        self.cancelled = False
        self.started = self.now()
        self.event = self.clock.schedule_once(self.tick, 0)

    def snapshot(self):
        ready = (
            sum(
                self.index.is_cached(r, self.catalog, language=self.language)
                for r in self.records
            )
            if self.started is not None
            else 0
        )
        return {
            'total': len(self.records),
            'ready': ready,
            'pending': len(self.records) - ready,
            'visited': self.cursor,
            'uncached': self.uncached,
            'active_ms': self.active_ms,
            'cancelled': self.cancelled,
        }

    def tick(self, dt):
        self.event = None
        if self.cancelled:
            return
        if self.busy():
            self.event = self.clock.schedule_once(self.tick, 0.016)
            return
        started = self.now()
        calls = visited = 0
        while self.cursor < len(self.records) and calls < 64 and visited < 512:
            if self.busy() or self.now() - started >= 0.004:
                break
            record = self.records[self.cursor]
            self.cursor += 1
            visited += 1
            if self.index.is_cached(record, self.catalog, language=self.language):
                continue
            calls += 1
            try:
                self.index.get(record, self.catalog, language=self.language)
            except KeyError, TypeError, ValueError, AttributeError:
                self.uncached += 1
        self.active_ms += (self.now() - started) * 1000
        if self.cursor < len(self.records):
            self.event = self.clock.schedule_once(self.tick, 0)
        else:
            self.report('FINISHED')

    def report(self, reason):
        if self.started is None:
            return
        try:
            self.emit(
                'performance',
                operation='inventory_card_preparation',
                duration_ms=self.active_ms,
                elapsed_ms=(self.now() - self.started) * 1000,
                endpoint='optional_background_card_preparation',
                over_100_ms=self.active_ms > 100,
                reason=reason,
                **self.snapshot(),
            )
        except Exception:
            pass

    def cancel(self, reason):
        active = self.event is not None
        if active:
            self.event.cancel()
            self.event = None
        self.cancelled = True
        if active:
            self.report(reason)
