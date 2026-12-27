"""Read exact source-bound APK startup on isolated CI, never user desktop."""

import hashlib, importlib.util, io, json, os, subprocess, tarfile, time, zipfile
from pathlib import Path

assert os.environ.get('GITHUB_ACTIONS') == 'true'
out = Path('build/a9_startup_diagnostic')
out.mkdir(parents=True, exist_ok=False)
probe = json.loads(Path('build/a3_probe_apk.json').read_text(encoding='utf-8'))
apk = Path(probe['apk'])
# The preceding fetcher checks the complete current runtime AND native build
# input manifests. A byte-identical earlier build is valid; a historical commit
# or APK digest literal would contradict that current-source contract.
assert probe['test_driver_commit'] == os.environ['GITHUB_SHA']
assert probe['metadata']['emulator_test_only'] is True
assert probe['artifact']['workflow_run']['head_branch'] == 'v029-phase2a'
with zipfile.ZipFile(apk) as package:
    assert package.testzip() is None
    with tarfile.open(
        fileobj=io.BytesIO(package.read('assets/private.tar')), mode='r:*'
    ) as staged:
        metadata = json.load(staged.extractfile('BUILD_METADATA.json'))
        assert metadata == probe['metadata']
        for name, digest in metadata['files'].items():
            # python-for-android replaces staged .py with compiled .pyc.
            # Source equality is attested by the fetcher's complete manifest;
            # compiled bytes are not misrepresented as raw source bytes.
            packed_name = name + 'c' if name.endswith('.py') else name
            member = staged.extractfile(packed_name)
            assert member is not None, ('missing staged member', packed_name)
            data = member.read()
            if name.endswith('.py'):
                assert len(data) > 16, packed_name
                assert data[:4] == importlib.util.MAGIC_NUMBER, packed_name
            else:
                assert hashlib.sha256(data).hexdigest() == digest, name


def adb(*args):
    return subprocess.run(['adb', *args], capture_output=True, timeout=60)


assert adb('get-serialno').stdout.decode().strip().startswith('emulator-')
install = adb('install', '-r', str(apk))
(out / 'install.txt').write_bytes(install.stdout + install.stderr)
assert install.returncode == 0
adb('logcat', '-c')
start = adb(
    'shell',
    'am',
    'start',
    '-W',
    '-n',
    'io.github.batlh.nte_gear_optimizer/org.kivy.android.PythonActivity',
    '--ez',
    'nte_ci_test',
    'true',
    '--ez',
    'nte_a3_cause',
    'true',
)
(out / 'start.txt').write_bytes(start.stdout + start.stderr)
samples = []
for i in range(45):
    time.sleep(2)
    p = adb('shell', 'pidof', 'io.github.batlh.nte_gear_optimizer')
    samples.append(
        {'seconds': 2 * (i + 1), 'exit': p.returncode, 'pid': p.stdout.decode().strip()}
    )
    if i in (4, 19, 44):
        (out / ('screen_' + str(i) + '.png')).write_bytes(
            adb('exec-out', 'screencap', '-p').stdout
        )
trace = adb('logcat', '-d', '-v', 'threadtime')
(out / 'logcat.txt').write_bytes(trace.stdout + trace.stderr)
for name, args in {
    'activity': ['shell', 'dumpsys', 'activity', 'activities'],
    'exit_info': [
        'shell',
        'dumpsys',
        'activity',
        'exit-info',
        'io.github.batlh.nte_gear_optimizer',
    ],
    'package': ['shell', 'dumpsys', 'package', 'io.github.batlh.nte_gear_optimizer'],
}.items():
    p = adb(*args)
    (out / (name + '.txt')).write_bytes(p.stdout + p.stderr)
result = {
    'status': 'PROCESS_RUNNING' if samples[-1]['pid'] else 'FAIL_STARTUP',
    'source': probe['metadata']['commit'],
    'driver': os.environ['GITHUB_SHA'],
    'apk_sha256': hashlib.sha256(apk.read_bytes()).hexdigest().upper(),
    'samples': samples,
    'scope': 'Diagnostic only; does not replace failed startup/product test.',
}
(out / 'result.json').write_text(
    json.dumps(result, indent=2) + '\n', encoding='utf-8', newline='\n'
)
print(result['status'])
