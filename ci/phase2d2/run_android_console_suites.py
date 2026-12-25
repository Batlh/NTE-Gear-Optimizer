"""CI only: collect every independent console suite, fail if any fails."""

import json
import os
from pathlib import Path
import subprocess
import sys

assert os.environ.get('GITHUB_ACTIONS') == 'true'
rows = []
for suite in [
    'tools/d1_console_android.py',
    'ci/phase2d1c/fixed_android.py',
    'ci/phase2d2/current_android.py',
]:
    result = subprocess.run([sys.executable, suite], check=False)
    rows.append({'suite': suite, 'returncode': result.returncode})
path = Path('build/d2_all_console_suites.json')
assert not path.exists()
path.write_text(
    json.dumps(
        {
            'status': 'PASS' if all(r['returncode'] == 0 for r in rows) else 'FAIL',
            'suites': rows,
        },
        indent=2,
    )
    + '\n',
    encoding='utf-8',
    newline='\n',
)
raise SystemExit(0 if all(r['returncode'] == 0 for r in rows) else 1)
