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
print(
    json.dumps(
        {
            'count': count,
            'referenced': referenced,
            'load_ms': values,
            'full_validation_equal': True,
            'pages_byte_equal': True,
        }
    )
)
