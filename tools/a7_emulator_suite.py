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
suite = sys.argv[1]
assert suite in ('touch-numbers', 'input-connection', 'catalog', 'variants')
out = Path('build/a7_emulator_install')
out.mkdir(parents=True, exist_ok=False)
apks = list(Path('emulator_apk').rglob('*.apk'))
assert len(apks) == 1, apks
apk = apks[0]
with zipfile.ZipFile(apk) as archive:
    with tarfile.open(
        fileobj=io.BytesIO(archive.read('assets/private.tar')), mode='r:*'
    ) as data:
        metadata = json.load(data.extractfile('BUILD_METADATA.json'))
assert metadata['commit'] == os.environ['GITHUB_SHA']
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

scripts = {
    'touch-numbers': [
        'test_android_touch.py',
        'a7_numbers_android.py',
        'a3_ime_refocus.py',
    ],
    'input-connection': ['a7_input_connection_android.py'],
    'catalog': ['a6_catalog_android.py', 'a9_filter_android.py'],
    'variants': ['a7_variants_android.py'],
}
env = dict(os.environ, NTE_EXPECT_REFOCUS_PASS='1')
try:
    for script in scripts[suite]:
        subprocess.run([sys.executable, 'tools/' + script], env=env, check=True)
finally:
    # Unlike a PID-filtered logcat reader, this also works after SIGABRT.
    trace = subprocess.run(
        [
            'adb',
            'exec-out',
            'run-as',
            'io.github.batlh.nte_gear_optimizer',
            'cat',
            'files/nte_debug/logs/native_fault_trace.txt',
        ],
        capture_output=True,
    )
    if trace.returncode == 0:
        (out / 'native_fault_trace.txt').write_bytes(trace.stdout)
