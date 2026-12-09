"""Read an existing own-repository build log; no build, UI or secret reads."""

import collections
import json
import os
from pathlib import Path
import re
import subprocess
import urllib.request
import urllib.parse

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


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        assert urllib.parse.urlparse(newurl).scheme == 'https'
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        # A GitHub log redirect uses a signed storage URL. Never forward the
        # repository-scoped API credential to that storage host.
        redirected.remove_header('Authorization')
        return redirected


request = urllib.request.Request(
    f'https://api.github.com/repos/{repo}/actions/jobs/{job_id}/logs',
    headers={
        'Authorization': 'Bearer ' + os.environ['GH_TOKEN'],
        'Accept': 'application/vnd.github+json',
        'X-GitHub-Api-Version': '2022-11-28',
    },
)
response = urllib.request.build_opener(SafeRedirect()).open(request, timeout=60)
osc = re.compile(r'\x1b\].*?(?:\x07|\x1b\\)')
ansi = re.compile(r'\x1b\[[0-9;]*[a-zA-Z]')
secret = re.compile(
    r'token|password|secret|authorization|cookie|credential|storepass|keypass', re.I
)
evidence = []
context = collections.deque(maxlen=8)
remaining = 0
lines = 0
for raw in response:
    lines += 1
    line = ansi.sub('', osc.sub('', raw.decode('utf-8', errors='replace'))).rstrip()
    line = ''.join(
        c for c in line if c == '\t' or (ord(c) >= 32 and not 127 <= ord(c) <= 159)
    )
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
response.close()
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
