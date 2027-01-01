"""Restore the pinned CI observer before the next isolated source process."""

from pathlib import Path
import hashlib, json, os, sys, playwright

assert os.environ.get('GITHUB_ACTIONS') == 'true'
out = Path(sys.argv[1])
proof = json.loads((out / 'PLAYWRIGHT_OBSERVER_FIX.json').read_bytes())
root = Path(playwright.__file__).parent / 'driver/package'
target = root / proof['file']
assert target.resolve().is_relative_to(root.resolve())
raw = (out / 'PLAYWRIGHT_DRIVER_ORIGINAL.js').read_bytes()
assert hashlib.sha256(raw).hexdigest() == proof['sha256_before']
assert hashlib.sha256(target.read_bytes()).hexdigest() == proof['sha256_after']
target.write_bytes(raw)
print(
    'Pinned observer restored byte-for-byte before separate source trial; CSP unchanged'
)
