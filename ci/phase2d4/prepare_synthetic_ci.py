"""CI-only isolated data overlay; every active src/web code byte stays identical."""

from pathlib import Path
import os, sys, json, shutil, hashlib, importlib.util

assert os.environ.get('GITHUB_ACTIONS') == 'true'
r = Path.cwd()
sys.path.insert(0, str(r / 'src'))
spec = importlib.util.spec_from_file_location(
    'd4_synthetic_fixtures', r / 'tests/test_data_update.py'
)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
questions, current = m.M.compile_data(
    m.BASE, m.SOURCE, json.loads(m.APPROVAL.read_bytes())
)
assert not questions
out = r / 'build/d4_synthetic'
out.mkdir(parents=True, exist_ok=False)
base, source, approval = m.fixture(out, current)
ap = out / 'SYNTHETIC_APPROVAL.json'
ap.write_bytes(m.M.encoded(approval))
package = out / 'package'
assert (
    m.M.main(
        [
            'build',
            '--base',
            str(base),
            '--source',
            str(source),
            '--approval',
            str(ap),
            '--output',
            str(package),
        ]
    )
    == 0
)
workspace = out / 'workspace'
workspace.mkdir()


def ignored(directory, names):
    return [n for n in names if n == '__pycache__' or n.endswith('.pyc')]


for name in (
    'src',
    'web',
    'tools',
    'tests',
    'data',
    'design',
    'third_party_licenses',
    'ci',
):
    shutil.copytree(r / name, workspace / name, ignore=ignored)
for name in ('LICENSE', 'THIRD_PARTY_NOTICES.md', 'pyproject.toml', 'HANDYTEST_2A.md'):
    shutil.copyfile(r / name, workspace / name)


def hashes(root):
    generated = {
        'src/nte_gear_optimizer_app/assets/' + name for name in m.M.FILES.values()
    }
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for name in ('src', 'web')
        for p in (root / name).rglob('*')
        if p.is_file()
        and p.relative_to(root).as_posix() not in generated
        and '__pycache__' not in p.parts
        and p.suffix != '.pyc'
    }


before = hashes(r)
for name in m.M.FILES.values():
    shutil.copyfile(
        package / 'assets' / name,
        workspace / 'src/nte_gear_optimizer_app/assets' / name,
    )
after = hashes(workspace)
assert before == after
(out / 'CODE_IDENTITY.json').write_text(
    json.dumps(
        {
            'status': 'PASS',
            'code_files': before,
            'synthetic_only': True,
            'original_repo_unchanged': True,
        },
        indent=2,
    )
    + '\n',
    encoding='utf-8',
    newline='\n',
)
print(workspace)
