"""Native App -> Web fixtures, generated solely through accepted App APIs."""

from copy import deepcopy
import hashlib, json, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src')]
from nte_gear_optimizer_app import comparison_storage as S
from nte_gear_optimizer_app import inventory_codec as I
from nte_gear_optimizer_app.inventory_canonical import seal, canonical
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog


def prepare(destination, metadata):
    destination.mkdir(parents=True, exist_ok=False)
    catalog = load_extended_catalog()
    version = metadata['app_version']
    f = ROOT / 'tests/fixtures/inventory_2c2/inventory_examples'
    one = (f / '01_module.json').read_bytes()
    doc = json.loads(one)
    changed = deepcopy(doc)
    changed['records'][0]['main_stats']['STAT_ATK']['value']['value'] = '321'
    changed['records'][0] = seal(changed['records'][0])
    (destination / 'one.json').write_bytes(one)
    (destination / 'conflict.json').write_bytes(canonical(changed))
    bulk = (
        ROOT / 'tests/fixtures/inventory_2c2b/INVENTAR_TEST_2000_SYNTHETISCH.json'
    ).read_bytes()
    (destination / 'original_2000.json').write_bytes(bulk)
    with tempfile.TemporaryDirectory() as folder:
        native = InventoryStore(folder, catalog, version)
        native.apply_import(native.plan_import(bulk), {})
        chunks = native.export()
        assert len(chunks) == 1
        (destination / 'app_export_2000.json').write_bytes(chunks[0])
    result = {
        'app_version': version,
        'records': len(json.loads(bulk)['records']),
        'source_record_id': doc['records'][0]['id'],
        'files': {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in destination.glob('*.json')
        },
    }
    (destination / 'FIXTURE_PROVENANCE.json').write_text(
        json.dumps(result, indent=2) + '\n', encoding='utf-8', newline='\n'
    )
    return result


if __name__ == '__main__':
    print(prepare(Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_bytes())))
