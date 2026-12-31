"""Create one synthetic persisted store with the SHA-bound original 2D-5b code."""

from pathlib import Path
import hashlib, json, os, sys

assert os.environ.get('GITHUB_ACTIONS') == 'true'
root, fixture, out = map(Path, sys.argv[1:])
sys.path.insert(0, str(root / 'src'))
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog

assert not out.exists()
records = json.loads(fixture.read_bytes())
InventoryStore(out, load_extended_catalog(), '0.29.0 Phase 2D-5b (Test)').commit(
    records=records
)
manifest = {
    p.relative_to(out).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
    for p in out.rglob('*')
    if p.is_file()
}
(out.parent / 'PREVIOUS_STORE_SHA256.json').write_text(
    json.dumps(
        {
            'source': 'SHA-bound frozen 2D5B source, same job',
            'synthetic_only': True,
            'files': manifest,
            'records': len(records),
        },
        indent=2,
    )
    + '\n',
    encoding='utf-8',
    newline='\n',
)
