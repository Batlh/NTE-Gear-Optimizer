"""Read an existing own-repository build log; no build, UI or secret reads."""

import collections
import json
import os
from pathlib import Path
import re
import subprocess

assert os.environ.get('GITHUB_ACTIONS') == 'true'
repo = 'Batlh/NTE-Gear-Optimizer'
assert os.environ['GITHUB_REPOSITORY'] == repo
run_id, job_id = 48412903657, 148693026962
expected = 'd893077f212d4beeb87db3733bf8232eb6009f80'
run = json.loads(
    subprocess.check_output(['gh', 'api', f'repos/{repo}/actions/runs/{run_id}'])
)
job = json.loads(
    subprocess.check_output(['gh', 'api', f'repos/{repo}/actions/jobs/{job_id}'])
)
assert run['head_sha'] == expected and job['run_id'] == run_id
assert job['conclusion'] == 'failure' and job['name'] == 'android-debug (x86_64)'
process = subprocess.Popen(
    ['gh', 'api', f'repos/{repo}/actions/jobs/{job_id}/logs'], stdout=subprocess.PIPE
)
ansi = re.compile(r'\x1b\[[0-9;]*[a-zA-Z]')
secret = re.compile(
    r'token|password|secret|authorization|cookie|credential|storepass|keypass', re.I
)
evidence = []
context = collections.deque(maxlen=8)
remaining = 0
lines = 0
for raw in process.stdout:
    lines += 1
    line = ansi.sub('', raw.decode('utf-8', errors='replace')).rstrip()
    # Never publish environment dumps, even when a native tool emits them.
    clean = re.sub(r'^\d{4}-\d\d-\d\dT\S+\s+', '', line).lstrip()
    if secret.search(line) or clean.startswith(('export ', '#     ', '# ENVIRONMENT')):
        continue
    hit = any(
        marker in clean
        for marker in (
            'FAILURE:',
            '* What went wrong:',
            'Could not ',
            'Caused by:',
            'No space left',
            'BUILD FAILED',
            'Execution failed for task',
            'error:',
        )
    )
    if hit:
        if remaining == 0:
            evidence.extend(context)
        remaining = max(remaining, 45)
    if remaining:
        evidence.append({'line': lines, 'text': line[:2500]})
        remaining -= 1
    context.append({'line': lines, 'text': line[:2500]})
code = process.wait()
assert code == 0, code
unique = {r['line']: r for r in evidence}
rows = [unique[n] for n in sorted(unique)][:350]
out = Path('build/a10_job_log_diagnostic')
out.mkdir(parents=True, exist_ok=False)
result = {
    'status': 'PASS_READ_ONLY_EVIDENCE' if rows else 'FAIL_NO_CAUSE_FOUND',
    'run': run_id,
    'job': job_id,
    'runtime_source': expected,
    'log_lines_read': lines,
    'bounded_evidence': rows,
    'scope': 'Read-only existing own-repository log; environment and credential-like lines omitted. No build/test execution.',
}
with (out / 'result.json').open('x', encoding='utf-8', newline='\n') as f:
    json.dump(result, f, ensure_ascii=False, indent=2)
print(json.dumps(result, ensure_ascii=False))
assert rows, 'No primary failure evidence retained'
