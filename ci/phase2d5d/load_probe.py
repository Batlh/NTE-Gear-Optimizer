"""Synthetic storage restart in an isolated source process; no UI."""

from pathlib import Path
from copy import deepcopy
import hashlib, json, sys, time, uuid

source, directory, count, referenced = (
    Path(sys.argv[1]),
    Path(sys.argv[2]),
    int(sys.argv[3]),
    sys.argv[4] == '1',
)
sys.path.insert(0, str(source / 'src'))
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.inventory_canonical import seal
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog

catalog = load_extended_catalog()
records = json.loads(
    (
        source / 'tests/fixtures/inventory_2c2b/INVENTAR_TEST_2000_SYNTHETISCH.json'
    ).read_bytes()
)['records']
for i in range(max(0, count - len(records))):
    row = deepcopy(records[i])
    row['id'] = str(uuid.UUID(int=i + 1, version=4))
    records.append(seal(row))
records = records[:count]
ids = ['synthetic-build-1'] if referenced else []
if referenced and records:
    original = json.loads(
        (
            source
            / 'tests/fixtures/inventory_2c2/inventory_examples/05_equipped_and_planned.json'
        ).read_bytes()
    )['records']
    assignment = next(r for r in original if r.get('relationship') == 'PLANNED')
    row = deepcopy(assignment)
    row['id'] = records[-1]['id']
    row['item_id'] = records[0]['id']
    records[-1] = seal(row)
if not (directory / 'inventory/inventory.json').exists():
    InventoryStore(directory, catalog, 'SYNTHETIC', build_ids=ids).commit(
        records=records
    )
store = InventoryStore(directory, catalog, 'SYNTHETIC', build_ids=ids).load()


def page_hashes():
    pointer = json.loads(store.path.read_bytes())
    p = store.directory / 'commits' / pointer['commit_id']
    return [
        hashlib.sha256(f.read_bytes()).hexdigest()
        for f in sorted(p.glob('part_*.json'))
    ]


before = page_hashes()
values = []
for _ in range(5):
    start = time.perf_counter()
    store = InventoryStore(directory, catalog, 'SYNTHETIC', build_ids=ids).load()
    values.append((time.perf_counter() - start) * 1000)
cached, _ = store._generation(store.path)
full, _ = store._generation(store.path, force_full=True)
assert cached == full and len(store.all_records()) == count
assert before == page_hashes()
contexts = []
if count == 2026:
    original_validator = InventoryStore._validate_group
    calls = [0]

    def observed(self, *args, **kwargs):
        calls[0] += 1
        return original_validator(self, *args, **kwargs)

    InventoryStore._validate_group = observed
    current_contract = hasattr(InventoryStore, '_matching_cache_context')
    for i in range(8):
        builds = ids + (['synthetic-unreferenced'] if i % 2 == 0 else [])
        prior = calls[0]
        started = time.perf_counter()
        changed = InventoryStore(
            directory, catalog, 'SYNTHETIC', build_ids=builds
        ).load()
        elapsed = (time.perf_counter() - started) * 1000
        assert changed.all_records() == store.all_records()
        if current_contract:
            assert calls[0] == prior
        contexts.append(
            {
                'kind': 'unreferenced_id_change',
                'load_ms': elapsed,
                'full_validation_calls': calls[0] - prior,
            }
        )
    if referenced:
        for present in (False, True):
            prior = calls[0]
            changed = InventoryStore(
                directory, catalog, 'SYNTHETIC', build_ids=ids if present else []
            ).load()
            observed_calls = calls[0] - prior
            cached_group, _ = changed._generation(changed.path)
            full_group, _ = changed._generation(changed.path, force_full=True)
            assert cached_group == full_group
            assert (
                len(changed.records) == count if present else len(changed.deferred) == 1
            )
            assert observed_calls >= 1
            contexts.append(
                {
                    'kind': 'reference_returns' if present else 'reference_missing',
                    'full_validation_calls': observed_calls,
                    'full_validation_equal': True,
                }
            )
    assert before == page_hashes()

print(
    json.dumps(
        {
            'count': count,
            'referenced': referenced,
            'load_ms': values,
            'context_probes': contexts,
            'full_validation_equal': True,
            'pages_byte_equal': True,
        }
    )
)
