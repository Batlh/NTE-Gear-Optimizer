"""Strict CI transfer of existing, bounded application JSONL journal files."""

import hashlib
import json
import re
import subprocess


def read_journal(package, output, *, runner=subprocess.run):
    transfer = {'status': 'FAIL', 'files': []}
    events = []
    try:
        listing = runner(
            ['adb', 'exec-out', 'run-as', package, 'ls', '-1', 'files/nte_debug/logs'],
            capture_output=True,
        )
        transfer['listing'] = {
            'returncode': listing.returncode,
            'stdout': listing.stdout.decode('utf-8'),
            'stderr': listing.stderr.decode('utf-8', errors='backslashreplace'),
        }
        if listing.returncode:
            raise RuntimeError('Cannot list application journal files')
        names = sorted(
            {
                name.rstrip('\r')
                for name in listing.stdout.decode('utf-8').split('\n')
                if re.fullmatch(r'events_[012]\.jsonl\r?', name)
            },
            reverse=True,
        )
        if 'events_0.jsonl' not in names:
            raise RuntimeError('Active application journal is missing')
        active = None
        for name in names:
            result = runner(
                [
                    'adb',
                    'exec-out',
                    'run-as',
                    package,
                    'cat',
                    'files/nte_debug/logs/' + name,
                ],
                capture_output=True,
            )
            # Keep raw output even if adb reports zero for a remote cat error.
            with (output / name).open('xb') as stream:
                stream.write(result.stdout)
            transfer['files'].append(
                {
                    'name': name,
                    'returncode': result.returncode,
                    'stderr': result.stderr.decode('utf-8', errors='backslashreplace'),
                    'bytes': len(result.stdout),
                    'sha256': hashlib.sha256(result.stdout).hexdigest(),
                }
            )
            if result.returncode:
                raise RuntimeError('Cannot transfer journal ' + name)
            if not result.stdout.endswith(b'\n'):
                raise RuntimeError('Incomplete JSONL journal ' + name)
            rows = []
            # JSONL uses LF; str.splitlines would split valid U+2028 in text.
            for number, line in enumerate(result.stdout.split(b'\n'), 1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line.decode('utf-8'))
                except (UnicodeError, json.JSONDecodeError) as error:
                    raise RuntimeError(
                        f'Invalid journal {name}, line {number}'
                    ) from error
                if (
                    not isinstance(row, dict)
                    or type(row.get('seq')) is not int
                    or not isinstance(row.get('session'), str)
                    or not row['session']
                ):
                    raise RuntimeError(f'Invalid journal event {name}, line {number}')
                rows.append(row)
            if name == 'events_0.jsonl':
                if not rows:
                    raise RuntimeError('Empty active application journal')
                active = rows[-1]['session']
            events.extend(rows)
        # Slot 2 can contain the previous app session. Its reused sequence
        # numbers must never substitute for a current selector measurement.
        current = [row for row in events if row['session'] == active]
        sequences = [row['seq'] for row in current]
        if len(set(sequences)) != len(sequences):
            raise RuntimeError('Ambiguous duplicate current journal sequence')
        transfer.update(
            status='PASS',
            active_session=active,
            previous_session_rows=len(events) - len(current),
            current_session_rows=len(current),
        )
        return current
    except Exception as error:
        transfer['error'] = str(error)
        raise
    finally:
        with (output / 'journal_transfer.json').open(
            'x', encoding='utf-8', newline='\n'
        ) as stream:
            json.dump(transfer, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
