"""Run independent fresh-app checks; preserve both primary failures."""

import json
import subprocess
import sys
from pathlib import Path

rows = []
scripts = (
    'a10_install_emulator.py',
    'a10_warmup_android.py',
    'a10_draw_android.py',
    'a10_controls_android.py',
)
assert sys.argv[1:] in ([], ['--controls-only'])
if sys.argv[1:] == ['--controls-only']:
    scripts = tuple(
        name
        for name in scripts
        if name not in ('a10_draw_android.py', 'a10_warmup_android.py')
    )
for script in scripts:
    result = subprocess.run([sys.executable, 'tools/' + script])
    rows.append({'script': script, 'returncode': result.returncode})
    if script == 'a10_install_emulator.py' and result.returncode:
        break
Path('build/a10_suite_result.json').write_text(
    json.dumps(rows, indent=2), encoding='utf-8', newline='\n'
)
assert all(row['returncode'] == 0 for row in rows), rows
