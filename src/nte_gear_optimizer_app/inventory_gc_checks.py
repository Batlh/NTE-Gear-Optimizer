"""Fixed synthetic checks, invoked only by the explicitly opted-in CI emulator.

No production entry point, no arbitrary code or path supplied by an intent.
Times are diagnostic; these checks do not claim a physical touch measurement.
"""

from contextlib import nullcontext, contextmanager
from copy import deepcopy
from functools import partial
from pathlib import Path
import gc, hashlib, json, sys, tempfile, time, tracemalloc

from .gesture_gc import GestureGCPolicy
from .inventory_load_gc import ValidatedLoadGC
from .inventory_store import InventoryStore


def run_checks(directory, catalog, records):
    root = Path(tempfile.mkdtemp(prefix='ci_gc_contract_', dir=directory))
    rows = []
    original = (gc.isenabled(), gc.get_threshold(), gc.get_freeze_count())
    assert original[2] == 0, 'Run fixed contract checks at idle in BASE only'
    records = deepcopy(records)
    assert records

    def row(name, function):
        started = time.perf_counter()
        value = function()
        rows.append(
            {
                'test': name,
                'status': 'PASS',
                'detail': value,
                'duration_ms': (time.perf_counter() - started) * 1000,
            }
        )

    def seed(name):
        store = InventoryStore(root / name, catalog, 'SYNTHETIC_GC_CONTRACT')
        store.commit(records=records)
        return store

    def pages(store):
        return {
            str(p.relative_to(store.directory)): hashlib.sha256(
                p.read_bytes()
            ).hexdigest()
            for p in store.directory.rglob('part_*.json')
        }

    def enabled_checks():
        result = []
        for enabled in (True, False):
            (gc.enable if enabled else gc.disable)()
            before = (gc.isenabled(), gc.get_threshold(), gc.get_freeze_count())
            with ValidatedLoadGC() as scope:
                assert gc.isenabled() == enabled
                data = json.loads('[1,2,3]')
            assert data == [1, 2, 3]
            assert (gc.isenabled(), gc.get_threshold(), gc.get_freeze_count()) == before
            result.append({'enabled': enabled, 'promoted': scope.promoted})
        (gc.enable if original[0] else gc.disable)()
        return result

    def faults():
        result = []
        for case in ('missing', 'hash', 'decode'):
            samples = []
            for optimized in (False, True):
                store = seed(f'{case}_{optimized}')
                if optimized:
                    store.validated_page_context = ValidatedLoadGC
                pointer = json.loads(store.path.read_bytes())
                folder = store.directory / 'commits' / pointer['commit_id']
                page = folder / 'part_000001.json'
                if case == 'missing':
                    # Preserve the source in place as an archive; no delete.
                    page.rename(page.with_suffix('.json_absent_fixture'))
                elif case == 'hash':
                    page.write_bytes(page.read_bytes() + b' ')
                before = (gc.isenabled(), gc.get_threshold(), gc.get_freeze_count())
                original_loads = json.loads

                def failing(payload, *a, **kw):
                    text = (
                        payload.decode('utf-8')
                        if isinstance(payload, bytes)
                        else payload
                    )
                    if '"content_type":"NTE_INVENTORY"' in text:
                        raise ValueError('Synthetic decoder failure')
                    return original_loads(payload, *a, **kw)

                try:
                    if case == 'decode':
                        json.loads = failing
                    store.load()
                finally:
                    json.loads = original_loads
                assert (
                    gc.isenabled(),
                    gc.get_threshold(),
                    gc.get_freeze_count(),
                ) == before
                samples.append(
                    {
                        'records': store.records,
                        'notices': [
                            n.replace(repr(str(page))[1:-1], '<PAGE>').replace(
                                str(page), '<PAGE>'
                            )
                            for n in store.notices
                        ],
                    }
                )
            assert samples[0] == samples[1], (case, [x['notices'] for x in samples])
            result.append({'case': case, 'same_data_and_error': True})
        return result

    def policy_checks():
        result = []
        for mode in ('BASE', 'FREEZE', 'DEFER', 'BOTH'):
            for touch in (False, True):
                samples = []
                for optimized in (False, True):
                    busy = [False]
                    policy = GestureGCPolicy(lambda: busy[0], clock=lambda: 0)
                    policy.request_mode(mode)
                    policy.idle()
                    frozen = gc.get_freeze_count()
                    try:
                        with (
                            ValidatedLoadGC(policy=policy)
                            if optimized
                            else nullcontext()
                        ):
                            json.loads('[1,2,3]')
                            if touch:
                                busy[0] = True
                                policy.begin()
                        assert gc.get_freeze_count() == frozen
                        during = (
                            gc.isenabled(),
                            policy.pause_owned,
                            policy.freeze_owned,
                            policy.deferred_gestures,
                            policy.idle_collections,
                            policy.freeze_calls,
                        )
                        busy[0] = False
                        policy.end()
                        policy.idle()
                        after = (
                            gc.isenabled(),
                            policy.pause_owned,
                            policy.freeze_owned,
                            policy.deferred_gestures,
                            policy.idle_collections,
                            policy.freeze_calls,
                        )
                    finally:
                        policy.stop()
                    samples.append(
                        (during, after, gc.get_threshold(), gc.get_freeze_count())
                    )
                assert samples[0] == samples[1], (mode, touch, samples)
                result.append(
                    {
                        'mode': mode,
                        'policy_begin_during_scope': touch,
                        'same_counters_ownership_enabled': True,
                    }
                )
        return result

    def data_checks():
        store = seed('data')
        before = pages(store)
        full, _ = store._generation(store.path, force_full=True)
        store.validated_page_context = ValidatedLoadGC
        cached, _ = store._generation(store.path)
        assert full == cached
        expected = deepcopy(store.records)
        readings = []
        already_tracing = tracemalloc.is_tracing()
        if not already_tracing:
            tracemalloc.start()
        try:
            for i in range(20):
                store.load()
                assert store.records == expected and pages(store) == before
                assert gc.get_freeze_count() == 0
                readings.append(
                    {
                        'reload': i + 1,
                        'traced_current_bytes': tracemalloc.get_traced_memory()[0],
                    }
                )
        finally:
            if not already_tracing:
                tracemalloc.stop()
        return {
            'same_full_and_cached_data': True,
            'page_sha256_unchanged': True,
            'zero_frozen_each_reload': True,
            'memory_readings': readings,
        }

    try:
        row('E03_02_ENABLED_DISABLED', enabled_checks)
        row('E03_03_FAULT_PHASES', faults)
        row('E03_04_POLICY_CONTRACT', policy_checks)
        row('E03_07_PAGE_AND_DATA_IDENTITY', data_checks)
    finally:
        gc.set_threshold(*original[1])
        (gc.enable if original[0] else gc.disable)()
    assert (gc.isenabled(), gc.get_threshold(), gc.get_freeze_count()) == original
    return {
        'status': 'PASS',
        'python_version': sys.version,
        'cases': rows,
        'scope': 'Actual runtime APIs and unchanged checked pages; policy-begin simulation is not an OS touch measurement',
    }
