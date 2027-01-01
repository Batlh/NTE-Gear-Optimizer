"""GC ownership and unchanged checked/full inventory behavior."""

from copy import deepcopy
from contextlib import contextmanager
import gc, json
from types import SimpleNamespace
import pytest
from nte_gear_optimizer_app.inventory_load_gc import ValidatedLoadGC
from nte_gear_optimizer_app.gesture_gc import GestureGCPolicy
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
from test_console_plans import F


class GC:
    def __init__(self):
        self.enabled = True
        self.frozen = 0
        self.threshold = (700, 10, 10)
        self.calls = []

    def isenabled(self):
        return self.enabled

    def enable(self):
        self.calls.append('enable')
        self.enabled = True

    def disable(self):
        self.calls.append('disable')
        self.enabled = False

    def get_threshold(self):
        return self.threshold

    def set_threshold(self, *values):
        self.calls.append(('threshold', values))
        self.threshold = values

    def get_freeze_count(self):
        return self.frozen

    def freeze(self):
        self.calls.append('freeze')
        self.frozen = 42

    def unfreeze(self):
        self.calls.append('unfreeze')
        self.frozen = 0

    def collect(self, *_):
        self.calls.append('collect')
        return 0

    def get_count(self):
        return (0, 0, 0)


def test_automatic_frequency_restored_without_changing_enabled_flag():
    api = GC()
    with ValidatedLoadGC(api=api) as scope:
        assert api.isenabled() and api.get_threshold() == (0, 10, 10)
    assert scope.promoted and api.isenabled() and api.get_threshold() == (700, 10, 10)
    assert api.frozen == 0 and 'collect' not in api.calls
    assert 'enable' not in api.calls and 'disable' not in api.calls


@pytest.mark.parametrize('external', ['disabled', 'frequency_zero', 'frozen'])
def test_foreign_gc_state_is_not_touched(external):
    api = GC()
    if external == 'disabled':
        api.enabled = False
    elif external == 'frequency_zero':
        api.threshold = (0, 10, 10)
    else:
        api.frozen = 123
    expected = (api.enabled, api.frozen, api.threshold)
    with ValidatedLoadGC(api=api):
        pass
    assert (api.enabled, api.frozen, api.threshold) == expected and api.calls == []


def test_load_exception_restores_threshold_and_does_not_promote():
    api = GC()
    with pytest.raises(OSError, match='Synthetic page read failure'):
        with ValidatedLoadGC(api=api):
            raise OSError('Synthetic page read failure')
    assert api.enabled and api.frozen == 0 and api.threshold == (700, 10, 10)
    assert 'freeze' not in api.calls


@pytest.mark.parametrize('mode', ['BASE', 'FREEZE', 'DEFER', 'BOTH'])
@pytest.mark.parametrize('touch_during', [False, True])
def test_gesture_policy_state_and_counters_equal_without_acceleration(
    mode, touch_during
):
    snapshots = []
    for optimized in (False, True):
        api = GC()
        busy = [False]
        policy = GestureGCPolicy(lambda: busy[0], api=api, clock=lambda: 0)
        policy.request_mode(mode)
        policy.idle()
        if optimized:
            with ValidatedLoadGC(policy=policy, api=api):
                if touch_during:
                    busy[0] = True
                    policy.begin()
        elif touch_during:
            busy[0] = True
            policy.begin()
        during = policy.snapshot()
        busy[0] = False
        policy.end()
        policy.idle()
        after = policy.snapshot()
        policy.stop()
        snapshots.append((during, after, api.enabled, api.frozen, api.threshold))
    assert snapshots[0] == snapshots[1]


def test_mode_switch_during_load_keeps_gesture_pause_owner():
    api = GC()
    busy = [False]
    policy = GestureGCPolicy(lambda: busy[0], api=api, clock=lambda: 0)
    with ValidatedLoadGC(policy=policy, api=api):
        policy.mode = 'DEFER'
        busy[0] = True
        policy.begin()
        assert policy.pause_owned and not api.enabled
    assert policy.pause_owned and policy.deferred_gestures == 1 and not api.enabled
    assert api.threshold == (700, 10, 10) and api.frozen == 0
    busy[0] = False
    policy.end()
    assert api.enabled


def seeded(tmp_path):
    catalog = load_extended_catalog()
    records = json.loads(F.read_bytes())['records']
    store = InventoryStore(tmp_path, catalog, 'SYNTHETIC')
    store.commit(records=records)
    return store


def state():
    return gc.isenabled(), gc.get_threshold(), gc.get_freeze_count()


def test_opt_in_only_for_valid_marker_and_checked_page(tmp_path):
    original = state()
    store = seeded(tmp_path)
    seen = []

    @contextmanager
    def observed():
        with ValidatedLoadGC() as scope:
            seen.append(scope)
            yield

    store.validated_page_context = observed
    cached, _ = store._generation(store.path)
    assert seen and all(s.promoted or not original[0] or original[2] for s in seen)
    count = len(seen)
    full, _ = store._generation(store.path, force_full=True)
    assert len(seen) == count and cached == full
    assert state() == original


def test_default_store_and_web_have_no_gc_opt_in(tmp_path):
    store = seeded(tmp_path)
    assert not hasattr(store, 'validated_page_context')
    assert store.load().records
    from test_web_storage import store as web_store

    web = web_store(tmp_path / 'web')
    assert not hasattr(web.inventory, 'validated_page_context')


def test_corrupt_page_rejected_before_gc_context(tmp_path):
    store = seeded(tmp_path)
    seen = []

    @contextmanager
    def observed():
        seen.append(True)
        yield

    store.validated_page_context = observed
    pointer = json.loads(store.path.read_bytes())
    directory = store.directory / 'commits' / pointer['commit_id']
    page = directory / 'part_000001.json'
    page.write_bytes(page.read_bytes() + b' ')
    before = state()
    store.load()
    assert not seen and store.notices and state() == before


def test_decoder_exception_after_context_entry_preserves_state_and_error(
    tmp_path, monkeypatch
):
    store = seeded(tmp_path)
    seen = []
    original_loads = json.loads

    @contextmanager
    def observed():
        with ValidatedLoadGC():
            seen.append(True)
            yield

    store.validated_page_context = observed

    def failing(payload, *args, **kwargs):
        text = payload.decode('utf-8') if isinstance(payload, bytes) else payload
        if '"content_type":"NTE_INVENTORY"' in text:
            raise ValueError('Synthetic decoder failure')
        return original_loads(payload, *args, **kwargs)

    before = state()
    with monkeypatch.context() as patch:
        patch.setattr(json, 'loads', failing)
        store.load()
    assert seen and any('Synthetic decoder failure' in n for n in store.notices)
    assert state() == before


def test_twenty_reloads_keep_pages_records_and_no_frozen_objects(tmp_path):
    store = seeded(tmp_path)
    store.validated_page_context = ValidatedLoadGC
    pointer = json.loads(store.path.read_bytes())
    directory = store.directory / 'commits' / pointer['commit_id']
    pages = {p.name: p.read_bytes() for p in directory.glob('part_*.json')}
    expected = deepcopy(store.records)
    before = state()
    for _ in range(20):
        store.load()
        assert store.records == expected and state() == before
    assert {p.name: p.read_bytes() for p in directory.glob('part_*.json')} == pages


def test_unknown_policy_is_skipped_without_blocking_valid_data():
    api = GC()
    with ValidatedLoadGC(api=api, policy=SimpleNamespace(mode='BASE')):
        pass
    assert api.calls == []


def test_application_policy_stop_during_load_restores_without_new_freeze():
    api = GC()
    policy = GestureGCPolicy(lambda: False, api=api, clock=lambda: 0)
    with ValidatedLoadGC(policy=policy, api=api) as scope:
        policy.stop()
    assert api.threshold == (700, 10, 10) and api.enabled and api.frozen == 0
    assert not scope.promoted and 'freeze' not in api.calls
