"""Same APK/unchanged scenarios; preserve complete startup evidence on failure."""

import json, os, subprocess, sys
from pathlib import Path
from ci_catalog_expectations import EXPECTED_ARK_IDS

assert os.environ.get('GITHUB_ACTIONS') == 'true'
out = Path('build/a9_catalog_recheck')
out.mkdir(parents=True, exist_ok=False)


def adb(*args):
    return subprocess.run(['adb', *args], capture_output=True, timeout=60)


assert adb('get-serialno').stdout.decode().strip().startswith('emulator-')
imes = adb('shell', 'ime', 'list', '-s').stdout.decode().splitlines()
keyboard = next(i.strip() for i in imes if 'latin' in i.lower())
for args in [
    ('shell', 'ime', 'enable', keyboard),
    ('shell', 'ime', 'set', keyboard),
    ('shell', 'settings', 'put', 'secure', 'show_ime_with_hard_keyboard', '1'),
]:
    assert adb(*args).returncode == 0
records = []
try:
    for script in [
        'a9_startup_diagnostic.py',
        'a6_catalog_android.py',
        'a9_filter_android.py',
    ]:
        result = subprocess.run([sys.executable, 'tools/' + script])
        records.append({'script': script, 'exit_code': result.returncode})
        log = adb('logcat', '-d', '-v', 'threadtime')
        (out / (script + '.logcat.txt')).write_bytes(log.stdout + log.stderr)
        assert result.returncode == 0, (script, result.returncode)
        if script == 'a9_startup_diagnostic.py':
            data = json.loads(
                Path('build/a9_startup_diagnostic/result.json').read_text(
                    encoding='utf-8'
                )
            )
            assert data['status'] == 'PROCESS_RUNNING' and all(
                r['pid'] for r in data['samples']
            )
            sys.path.insert(0, str(Path('src').resolve()))
            from nte_gear_optimizer_app.probe_protocol import decode_probe

            probe = decode_probe(log.stdout.decode('utf-8', errors='strict'))
            assert (
                probe['step'] == 0
                and len(probe['selectors']['Ark']['choices'])
                == len(EXPECTED_ARK_IDS) + 1
            )
    status = 'PASS'
finally:
    for key, args in {
        'exit': [
            'shell',
            'dumpsys',
            'activity',
            'exit-info',
            'io.github.batlh.nte_gear_optimizer',
        ],
        'activity': ['shell', 'dumpsys', 'activity', 'activities'],
    }.items():
        r = adb(*args)
        (out / (key + '.txt')).write_bytes(r.stdout + r.stderr)
    (out / 'result.json').write_text(
        json.dumps(
            {
                'status': locals().get('status', 'FAIL'),
                'records': records,
                'keyboard': keyboard,
                'scope': 'Exact source-bound current APK; approved catalog determines expected choice count. German configuration prepared by unchanged a7_prepare_locale. No runtime fix assumed from a passing repetition.',
            },
            indent=2,
        )
        + '\n',
        encoding='utf-8',
        newline='\n',
    )
