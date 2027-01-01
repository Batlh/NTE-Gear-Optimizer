"""Extract exact delivered ALT archive in hosted CI, without modifying input."""

from pathlib import Path
import hashlib, os, subprocess, zipfile, io, json

assert os.environ.get('GITHUB_ACTIONS') == 'true'
raw = subprocess.check_output(
    ['git', 'archive', '--format=zip', '84b6d3bad79b5b726c456685dd8f99772060c6eb']
)
bound = json.loads((Path(__file__).parent / 'ALT_SOURCE_FILES.json').read_bytes())
target = Path('build/d5e_sources/ALT').resolve()
assert not target.exists()
subprocess.run(
    [
        'git',
        'worktree',
        'add',
        '--no-checkout',
        '--detach',
        str(target),
        bound['commit'],
    ],
    check=True,
)
with zipfile.ZipFile(io.BytesIO(raw)) as z:
    actual = {
        n: hashlib.sha256(z.read(n)).hexdigest().upper()
        for n in z.namelist()
        if not n.endswith('/')
    }
    assert actual == bound['files'], 'ALT source bytes differ from delivered snapshot'
    assert z.comment.decode().strip() == '84b6d3bad79b5b726c456685dd8f99772060c6eb'
    for name in z.namelist():
        path = target / name
        assert path.resolve().is_relative_to(target)
        if not name.endswith('/'):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(z.read(name))
proof = {
    'delivered_zip_sha256': bound['delivered_zip_sha256'],
    'ci_archive_sha256': hashlib.sha256(raw).hexdigest().upper(),
    'source_files': len(actual),
    'all_file_bytes_equal': actual == bound['files'],
}
(target.parent / 'ALT_SOURCE_BINDING.json').write_text(
    json.dumps(proof, indent=2) + '\n', encoding='utf-8', newline='\n'
)
print(proof)
