"""Explicit new-comparison action, with unchanged on-disk record format."""

from copy import deepcopy
from datetime import datetime

from .comparison_storage import snapshot, restore
from .viewmodel import ComparisonViewModel


def content(state):
    return {k: v for k, v in state.items() if k != 'step'}


def _empty(vm, store):
    return content(snapshot(vm)) == content(
        snapshot(ComparisonViewModel(vm.catalog))
    ) and not (store.current or {}).get('inventory_refs', {})


def matching_saved(vm, store):
    if _empty(vm, store):
        return None
    from .comparison_storage import data_stamp

    state = content(snapshot(vm))
    current = store.current or {}
    refs = current.get('inventory_refs', {})
    stamp = current.get('data_stamp', data_stamp(vm.catalog))
    matches = [
        (index, row)
        for index, row in enumerate(store.records)
        if content(row['state']) == state
        and row.get('inventory_refs', {}) == refs
        and row['data_stamp'] == stamp
    ]
    return (
        max(
            matches,
            key=lambda pair: (datetime.fromisoformat(pair[1]['updated_utc']), pair[0]),
        )[1]
        if matches
        else None
    )


def saved_comparison_notice(vm, store):
    record = matching_saved(vm, store)
    return (
        f'Der vorherige Vergleich ist gespeichert als „{record["name"]}“.'
        if record
        else ''
    )


def has_unsaved(vm, store):
    return not _empty(vm, store) and matching_saved(vm, store) is None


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
