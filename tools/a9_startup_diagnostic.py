"""Read exact source-bound APK startup on isolated CI, never user desktop."""

import hashlib, json, os, subprocess, time
from pathlib import Path

assert os.environ.get('GITHUB_ACTIONS') == 'true'
out = Path('build/a9_startup_diagnostic')
out.mkdir(parents=True, exist_ok=False)
probe = json.loads(Path('build/a3_probe_apk.json').read_text(encoding='utf-8'))
apk = Path(probe['apk'])
assert (
    hashlib.sha256(apk.read_bytes()).hexdigest().upper()
    == '5090D5A9A17BF33EF60DD6C1A766FCC20D3AB11D4220A2E0EE451C1E8520496D'
)
assert probe['metadata']['commit'] == '4d24d0e9cbc3faed16caabcbb0a19dc8f64ab5e4'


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
