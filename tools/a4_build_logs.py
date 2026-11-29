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
attempts = []


def safe_failure(process, method):
    error = process.stderr.decode('utf-8', errors='replace')
    codes = re.findall(r'HTTP (\d{3})', error)
    reason = next(
        (
            name
            for text, name in (
                ('API rate limit exceeded', 'API_RATE_LIMIT'),
                ('Resource not accessible', 'RESOURCE_ACCESS_DENIED'),
                ('Not Found', 'NOT_FOUND'),
                ('Bad credentials', 'AUTHENTICATION_FAILED'),
                ('failed to create request', 'REQUEST_FAILED'),
            )
            if text.lower() in error.lower()
        ),
        'UNCLASSIFIED_CLI_ERROR',
    )
    return {
        'method': method,
        'exit': process.returncode,
        'http_codes': codes,
        'reason': reason,
    }


attempts.append(safe_failure(result, 'job_logs_api'))
if result.returncode != 0:
    result = subprocess.run(
        [
            'gh',
            'run',
            'view',
            '46249799268',
            '--repo',
            'Batlh/NTE-Gear-Optimizer',
            '--job',
            str(JOB),
            '--log',
        ],
        capture_output=True,
    )
    attempts.append(safe_failure(result, 'run_job_log_archive'))
with (root / 'fetch_status.json').open('x', encoding='utf-8', newline='\n') as f:
    json.dump(
        {'source_job': JOB, 'attempts': attempts, 'credential_output': 'omitted'},
        f,
        indent=2,
    )
assert result.returncode == 0, 'CI log read unavailable; see redacted status codes'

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
