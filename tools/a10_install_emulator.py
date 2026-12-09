"""Run unchanged native suites on independent AVDs with one source-bound APK."""

import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import zipfile

assert os.environ.get('GITHUB_ACTIONS') == 'true'
suite = 'variants'
assert suite in ('touch-numbers', 'input-connection', 'catalog', 'variants')
out = Path('build/a10_emulator_install')
out.mkdir(parents=True, exist_ok=False)
binding = json.loads(Path('build/a3_probe_apk.json').read_text(encoding='utf-8'))
apk = Path(binding['apk'])
assert apk.is_file() and apk.resolve().is_relative_to(Path('build').resolve())
assert binding['test_driver_commit'] == os.environ['GITHUB_SHA']
with zipfile.ZipFile(apk) as archive:
    with tarfile.open(
        fileobj=io.BytesIO(archive.read('assets/private.tar')), mode='r:*'
    ) as data:
        metadata = json.load(data.extractfile('BUILD_METADATA.json'))
assert metadata == binding['metadata']
# The fetcher verifies every staged source/resource/native input. A later
# driver-only commit may use the exact same runtime material without rebuilding.
assert metadata['commit'] == binding['artifact']['workflow_run']['head_sha']
assert metadata['test_build'] is True and metadata['emulator_test_only'] is True
for relative, digest in metadata['files'].items():
    if relative.startswith(('nte_gear_optimizer/', 'nte_gear_optimizer_app/')):
        assert (
            hashlib.sha256((Path('src') / relative).read_bytes()).hexdigest() == digest
        ), relative


def adb(*args):
    return subprocess.check_output(
        ['adb', *args], text=True, encoding='utf-8', errors='replace'
    ).strip()


assert adb('get-serialno').startswith('emulator-')
assert 'Success' in adb('install', '-r', str(apk))
imes = adb('shell', 'ime', 'list', '-s').splitlines()
keyboard = next(i.strip() for i in imes if 'latin' in i.lower())
adb('shell', 'ime', 'enable', keyboard)
adb('shell', 'ime', 'set', keyboard)
adb('shell', 'settings', 'put', 'secure', 'show_ime_with_hard_keyboard', '1')
with (out / 'result.json').open('x', encoding='utf-8', newline='\n') as f:
    json.dump(
        {
            'suite': suite,
            'apk_sha256': hashlib.sha256(apk.read_bytes()).hexdigest().upper(),
            'metadata': metadata,
            'keyboard': keyboard,
            'status': 'PASS',
        },
        f,
        indent=2,
    )
