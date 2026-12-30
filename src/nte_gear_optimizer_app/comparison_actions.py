"""Explicit new-comparison action, with unchanged on-disk record format."""

from copy import deepcopy

from .comparison_storage import snapshot, restore
from .viewmodel import ComparisonViewModel


def content(state):
    return {k: v for k, v in state.items() if k != 'step'}


def has_unsaved(vm, store):
    state = content(snapshot(vm))
    refs = (store.current or {}).get('inventory_refs', {})
    if state == content(snapshot(ComparisonViewModel(vm.catalog))) and not refs:
        return False
    return not any(
        content(r['state']) == state and r.get('inventory_refs', {}) == refs
        for r in store.records
    )


def start_new(vm, store):
    fresh = ComparisonViewModel(vm.catalog)
    previous = store.current
    # save_current already preserves a held newer-version autosave before
    # replacing it. Clear only the active origin so the new record receives
    # today's stamp and no previous inventory references.
    store.current = None
    try:
        store.save_current(fresh)
    except Exception:
        store.current = previous
        raise
    restore(vm, snapshot(fresh))
    return deepcopy(store.current)
