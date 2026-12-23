"""CI-only: native pointer counterprobe must reproduce the specific H01 defect."""

import json, os, subprocess, sys
from pathlib import Path

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
base = 'c5680c4610b13d2e79e3fa5c6eb3b94af228b0d1'
for name in ['console_widgets.py', 'console_menu.py', 'console_plans.py']:
    path = 'src/nte_gear_optimizer_app/' + name
    Path(path).write_bytes(subprocess.check_output(['git', 'show', base + ':' + path]))
completed = subprocess.run(
    [sys.executable, 'tools/d1_console_windows.py', '320x640', '1']
)
proof = json.loads(
    Path('build/d1_console_windows/320x640_1/result.json').read_text(encoding='utf-8')
)
assert completed.returncode != 0 and proof['status'] == 'FAIL', proof
assert 'H01_NATIVE_CASE' in json.dumps(proof), proof
Path('build/d1_console_windows/EXPECTED_OLD_FAILURE.json').write_text(
    json.dumps(
        {
            'status': 'PASS_EXPECTED_SPECIFIC_OLD_NATIVE_FAILURE',
            'base': base,
            'case': os.environ['NTE_D1B_BASELINE_CASE'],
            'original': proof,
        },
        indent=2,
    )
    + '\n',
    encoding='utf-8',
    newline='\n',
)
