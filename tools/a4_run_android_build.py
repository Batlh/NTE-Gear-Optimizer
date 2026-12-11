"""CI build wrapper preserving a small redacted failure tail, not secret values."""

from collections import deque
import gzip
import json
import os
from pathlib import Path
import re
import subprocess
import sys


def safe_line(line):
    # Remote terminal controls are data only: remove them before artifact output.
    line = re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', line)
    line = ''.join(
        ch for ch in line if ch in '\n\t' or ord(ch) >= 32 and ord(ch) != 127
    )
    if re.search(
        r'(?i)(token|password|secret|authorization|credential|storepass|keypass|signing_store|keystore|private_key)',
        line,
    ):
        return '[credential-related build line omitted]\n'
    return line[:4000] + (' [line truncated]\n' if len(line) > 4000 else '')


def main():
    assert os.environ.get('GITHUB_ACTIONS') == 'true'
    tail = deque(maxlen=250)
    out = Path('build')
    out.mkdir(exist_ok=True)
    before = deque(maxlen=8)
    first_errors, last_errors = [], deque(maxlen=16)
    active_context = None
    context_remaining = 0
    stored_bytes = 0
    full_truncated = False
    error_pattern = re.compile(
        r'(?i)(traceback|exception|errorreturncode|\berror[:\s]|\bfatal|\bfailed|\bfailure|could not|no such file|undefined reference)'
    )
    process = subprocess.Popen(
        ['buildozer', '-v', 'android', 'debug'],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding='utf-8',
        errors='replace',
    )
    with (out / 'android_build_redacted.log.gz').open('xb') as raw:
        with gzip.GzipFile(fileobj=raw, mode='wb', compresslevel=1) as archive:
            for line in process.stdout:
                safe = safe_line(line)
                sys.stdout.write(safe)
                tail.append(safe)
                encoded = safe.encode('utf-8')
                if stored_bytes + len(encoded) <= 64 * 1024 * 1024:
                    archive.write(encoded)
                    stored_bytes += len(encoded)
                else:
                    full_truncated = True
                if active_context is not None and context_remaining > 0:
                    active_context.append(safe)
                    context_remaining -= 1
                if error_pattern.search(safe):
                    active_context = list(before) + [safe]
                    context_remaining = 12
                    if len(first_errors) < 16:
                        first_errors.append(active_context)
                    else:
                        last_errors.append(active_context)
                before.append(safe)
    code = process.wait()
    with (out / 'android_build_primary_errors.txt').open(
        'x', encoding='utf-8', newline='\n'
    ) as f:
        f.write(
            'Candidate error contexts, redacted; first16 and last16, not a causal classification.\n'
        )
        for index, context in enumerate(first_errors + list(last_errors), 1):
            f.write('\n--- Context ' + str(index) + ' ---\n' + ''.join(context))
    with (out / 'android_build_tail.txt').open(
        'x', encoding='utf-8', newline='\n'
    ) as f:
        f.write(''.join(tail))
    with (out / 'android_build_diagnostic.json').open(
        'x', encoding='utf-8', newline='\n'
    ) as f:
        json.dump(
            {
                'exit_code': code,
                'command': ['buildozer', '-v', 'android', 'debug'],
                'tail_lines': len(tail),
                'redacted_log_bytes': stored_bytes,
                'redacted_log_truncated': full_truncated,
                'error_context_count': len(first_errors) + len(last_errors),
                'scope': 'Last250lines plus first16/last16 error contexts and redacted gzip log (64MiB cap, explicitly marked). Credential-related lines omitted in console and artifacts.',
            },
            f,
            indent=2,
        )
        f.write('\n')
    return code


if __name__ == '__main__':
    raise SystemExit(main())
