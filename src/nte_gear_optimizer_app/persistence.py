"""Ordered background persistence; Kivy-free scheduling and lifecycle tests."""

from .data_stamps import is_current_stamp

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from .comparison_storage import ComparisonStore, data_stamp, restore, snapshot
from .viewmodel import ComparisonViewModel


class PersistenceController:
    def __init__(self, directory, vm, app_version, clock, busy, emit, notify):
        self.vm, self.clock, self.busy = vm, clock, busy
        self.emit, self.notify = emit, notify
        from time import perf_counter

        started = perf_counter()
        self.store = ComparisonStore(directory, vm.catalog, app_version).load()
        self.load_ms = (perf_counter() - started) * 1000
        self.emit(
            'performance',
            operation='storage_load',
            duration_ms=round(self.load_ms, 3),
            over_100_ms=self.load_ms > 100,
            records=len(self.store.records),
            endpoint='validated_records_loaded',
        )
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='NTE-storage')
        self.pending = None
        self.event = None
        self.futures = []
        self.closed = False
        self.edited = False
        if self.store.current:
            try:
                restore(vm, self.store.current['state'])
            except ValueError as error:
                vm.step = 0
                self.store.notices.append(
                    'Wiederherstellung unvollständig: ' + str(error)
                )
        self.last_state = snapshot(vm)

    def status(self):
        rows = []
        current = self.store.current
        foreign = [
            r
            for r in self.store.records
            if not is_current_stamp(self.vm.catalog, r['data_stamp'])
        ]
        if self.store.newer_count():
            rows.append(
                f'{self.store.newer_count()} Einträge benötigen eine neuere App-Version; sie bleiben erhalten.'
            )
        old_messages = {r['name'] + ': anderer Datenstand – vorläufig' for r in foreign}
        return list(
            dict.fromkeys(
                rows + [n for n in self.store.notices if n not in old_messages]
            )
        )

    def submit(self, action, callback=None):
        if self.closed:
            return None
        future = self.pool.submit(action)
        self.futures = [f for f in self.futures if not f.done()] + [future]

        def finish(f):
            def deliver(_):
                try:
                    result = f.result()
                    if callback:
                        callback(result)
                except Exception as error:
                    self.emit(
                        'storage_error', reason=type(error).__name__, detail=str(error)
                    )
                    self.notify('Nicht gespeichert/geladen: ' + str(error))

            self.clock.schedule_once(deliver, 0)

        future.add_done_callback(finish)
        return future

    def completed_change(self):
        if self.closed:
            return
        current = snapshot(self.vm)
        if {k: v for k, v in current.items() if k != 'step'} != {
            k: v for k, v in self.last_state.items() if k != 'step'
        }:
            self.edited = True
        self.last_state = deepcopy(current)
        self.pending = (current, self.edited)
        if self.event is not None:
            self.event.cancel()
        self.event = self.clock.schedule_once(self._idle_save, 0.35)

    def _idle_save(self, _):
        self.event = None
        if self.busy():
            self.event = self.clock.schedule_once(self._idle_save, 0.2)
            return
        self.flush(wait=False)

    def _model(self, state):
        vm = ComparisonViewModel(self.vm.catalog)
        restore(vm, state)
        return vm

    def flush(self, *, wait=True):
        if self.closed:
            return
        if self.event is not None:
            self.event.cancel()
            self.event = None
        if self.pending is not None:
            state, edited = self.pending
            self.pending = None
            self.submit(
                lambda: self.store.save_current(self._model(state), edited=edited),
                lambda _: self.notify('\n'.join(self.status())),
            )
        if wait:
            # Pause/stop only, outside the render path. Ordered queue finishes
            # its durable atomic commit before shutdown or explicit exit.
            for future in list(self.futures):
                try:
                    future.result()
                except Exception as error:
                    self.notify('Nicht gespeichert: ' + str(error))

    def save_named(self, name, overwrite, callback):
        state, edited = snapshot(self.vm), self.edited
        self.flush(wait=False)
        return self.submit(
            lambda: self.store.save_named(
                self._model(state), name, overwrite=overwrite, edited=edited
            ),
            callback,
        )

    def adopt_inventory(self, slot, result, callback):
        if slot not in ('x', 'y'):
            raise ValueError('Nur aktuelles/neues Teil freigegeben')
        self.flush(wait=False)
        setattr(self.vm, 'item_' + slot, deepcopy(result['inputs']))
        self.vm.last_result = None
        state = snapshot(self.vm)
        self.last_state = deepcopy(state)
        self.edited = True

        def persist():
            from .comparison_storage import seal

            self.store.save_current(self._model(state), edited=True)
            current = deepcopy(self.store.current)
            refs = current.setdefault('inventory_refs', {})
            refs[slot] = deepcopy(result['reference'])
            self.store.commit(current=seal(current), replace_current=True)
            return current

        return self.submit(persist, callback)

    def load_named(self, identifier):
        self.flush()
        record = next(r for r in self.store.records if r['id'] == identifier)
        restore(self.vm, record['state'])
        self.store.current = deepcopy(record)
        self.last_state = snapshot(self.vm)
        self.edited = False
        self.pending = (self.last_state, False)
        self.flush(wait=False)

    def stop(self):
        self.flush()
        self.closed = True
        self.pool.shutdown(wait=True)
