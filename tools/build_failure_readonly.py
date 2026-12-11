"""Read one existing CI log; never retry/cancel/build or inspect token values."""

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

assert os.environ.get('GITHUB_ACTIONS') == 'true'
job = 149645798291
target = Path('build/read_only_build_diagnostic')
target.mkdir(parents=True, exist_ok=True)
result = subprocess.run(
    [
        'gh',
        'api',
        '--allow-escape-sequences',
        f'repos/Batlh/NTE-Gear-Optimizer/actions/jobs/{job}/logs',
    ],
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    check=False,
)
if result.returncode:
    message = result.stderr.decode('utf-8', errors='replace')
    message = re.sub(r'https?://\S+', '[URL omitted]', message)
    safe = '\n'.join(
        line
        for line in message.splitlines()
        if not re.search(r'password|token|secret|credential|authorization', line, re.I)
    )
    (target / 'fetch_failure.json').write_text(
        json.dumps(
            {
                'status': 'FAIL',
                'job': job,
                'returncode': result.returncode,
                'message': safe[:4000],
                'scope': 'Read-only fetch; no retry or job mutation.',
            },
            ensure_ascii=False,
            indent=2,
        )
        + '\n',
        encoding='utf-8',
        newline='\n',
    )
    raise SystemExit('Read-only log fetch failed; exact sanitized response retained')
raw = result.stdout
assert len(raw) <= 32 * 1024 * 1024
decoded = raw.decode('utf-8-sig', errors='replace')
decoded = re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', decoded)
decoded = re.sub(r'\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)', '', decoded)
decoded = ''.join(
    ch for ch in decoded if ch in '\n\t' or (ord(ch) >= 32 and ord(ch) != 127)
)
lines = decoded.splitlines()
wanted = set()
for index, line in enumerate(lines):
    if re.search(
        r'FAILURE:|What went wrong|Execution failed|Could not resolve|Could not GET|error:|Exception|timed out|No space left|Daemon.*disappear',
        line,
        re.I,
    ):
        wanted.update(range(max(0, index - 3), min(len(lines), index + 18)))
kept = [
    str(i + 1) + ': ' + lines[i]
    for i in sorted(wanted)
    if not re.search(
        r'password|token|secret|credential|keystore|storepass|keypass|authorization',
        lines[i],
        re.I,
    )
]
(target / 'primary_context.txt').write_text(
    '\n'.join(kept) + '\n', encoding='utf-8', newline='\n'
)
(target / 'binding.json').write_text(
    json.dumps(
        {
            'job': job,
            'log_sha256': hashlib.sha256(raw).hexdigest().upper(),
            'raw_bytes': len(raw),
            'lines': len(lines),
            'scope': 'READ_ONLY exact existing job log. GH uses workflow read-only credentials; no token value read/printed, no job mutation.',
        },
        ensure_ascii=False,
        indent=2,
    )
    + '\n',
    encoding='utf-8',
    newline='\n',
)
print('Sanitized diagnostic context captured for job', job)
