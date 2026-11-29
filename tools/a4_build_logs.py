"""Read completed own CI job logs inside CI; only redacted failure excerpts."""

import json
import os
import re
import subprocess
from collections import deque
from pathlib import Path

assert os.environ.get('GITHUB_ACTIONS') == 'true'
JOB = 141305211050
root = Path('build/a7_build_diagnostic')
root.mkdir(parents=True, exist_ok=False)
result = subprocess.run(
    ['gh', 'api', f'repos/Batlh/NTE-Gear-Optimizer/actions/jobs/{JOB}/logs'],
    capture_output=True,
)
assert result.returncode == 0, (
    'Authenticated CI log read failed; credential output omitted'
)
before = deque(maxlen=80)
excerpt = []
remaining = 0
for raw in result.stdout.decode('utf-8', errors='replace').splitlines():
    line = re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', raw)
    if re.search(
        r'(?i)token|password|secret|authorization|credential|storepass|keypass', line
    ):
        line = '[credential-related line omitted]'
    if re.search(r'(^|\s)#\s+[A-Za-z_]+\s*=', line):
        continue
    trigger = re.search(
        r'FAILURE: Build failed|> Task .*FAILED|What went wrong|Execution failed for task',
        line,
    )
    if trigger:
        if not excerpt:
            excerpt.extend(before)
        remaining = 50
    if trigger or remaining:
        excerpt.append(line[:1500])
        remaining = max(0, remaining - 1)
    before.append(line[:1500])
    if len(excerpt) >= 400:
        break
assert excerpt, 'No decisive Gradle section found; do not guess cause'
payload = {
    'source_job': JOB,
    'source_commit': '82137b853bdf04c29919d63d6d201697e1c87154',
    'scope': 'redacted Gradle error contexts only',
    'excerpt': excerpt,
}
with (root / 'gradle_failure_excerpt.json').open(
    'x', encoding='utf-8', newline='\n'
) as f:
    json.dump(payload, f, ensure_ascii=False, indent=2)
print(
    json.dumps({'status': 'CAPTURED', 'source_job': JOB, 'excerpt_lines': len(excerpt)})
)
