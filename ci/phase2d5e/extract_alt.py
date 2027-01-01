"""Extract exact delivered ALT archive in hosted CI, without modifying input."""

from pathlib import Path
import hashlib, os, subprocess, zipfile, io

assert os.environ.get('GITHUB_ACTIONS') == 'true'
raw = subprocess.check_output(
    ['git', 'archive', '--format=zip', '84b6d3bad79b5b726c456685dd8f99772060c6eb']
)
assert (
    hashlib.sha256(raw).hexdigest().upper()
    == '40F2C6F9FD49987D3F2F88049DFD1DF0ABA27E736D7F54D63FB819C2E1E3FD9F'
)
target = Path('build/d5e_sources/ALT').resolve()
assert not target.exists()
with zipfile.ZipFile(io.BytesIO(raw)) as z:
    assert z.comment.decode().strip() == '84b6d3bad79b5b726c456685dd8f99772060c6eb'
    for name in z.namelist():
        path = target / name
        assert path.resolve().is_relative_to(target)
        if not name.endswith('/'):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(z.read(name))
print(target)
