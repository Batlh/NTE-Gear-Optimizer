"""Preserve generated fixture state between independent disposable AVD tests.

No product hook, data deletion, alternate storage path or state injection.
The new 2C-1 restart tests deliberately DO NOT call this helper.
"""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import uuid

PACKAGE = 'io.github.batlh.nte_gear_optimizer'
FILES = (
    'comparisons.json',
    'comparisons.json.bak',
    'settings.json',
    'settings.json.bak',
)


def preserve_fixture_state(ui, label):
    assert os.environ.get('GITHUB_ACTIONS') == 'true'
    assert ui.adb('get-serialno').strip().startswith('emulator-')
    assert ui.adb('shell', 'getprop', 'ro.kernel.qemu').strip() == '1'
    assert not subprocess.run(
        ['adb', 'shell', 'pidof', PACKAGE],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ).stdout.strip(), 'Stop the fixture process before preserving its files'
    root_names = set(ui.adb('shell', 'run-as', PACKAGE, 'ls', '-1').splitlines())
    names = (
        set(ui.adb('shell', 'run-as', PACKAGE, 'ls', '-1', 'files').splitlines())
        if 'files' in root_names
        else set()
    )
    identifier = label + '_' + uuid.uuid4().hex
    native_dir = 'files/ci_preserved/' + identifier
    local = ui.out / 'preserved_app_state' / identifier
    local.mkdir(parents=True, exist_ok=False)
    if names.intersection(FILES):
        ui.adb('shell', 'run-as', PACKAGE, 'mkdir', '-p', native_dir)
    records = []
    for name in FILES:
        if name not in names:
            continue
        before = subprocess.check_output(
            ['adb', 'exec-out', 'run-as', PACKAGE, 'cat', 'files/' + name]
        )
        ui.adb(
            'shell', 'run-as', PACKAGE, 'mv', 'files/' + name, native_dir + '/' + name
        )
        after = subprocess.check_output(
            ['adb', 'exec-out', 'run-as', PACKAGE, 'cat', native_dir + '/' + name]
        )
        assert before == after, 'Fixture archive was not byte-preserving'
        (local / name).write_bytes(after)
        records.append(
            {
                'name': name,
                'sha256': hashlib.sha256(after).hexdigest(),
                'bytes': len(after),
            }
        )
    (local / 'manifest.json').write_text(
        json.dumps(
            {
                'label': label,
                'native_archive': native_dir,
                'files': records,
                'scope': 'Generated state of previous independent AVD fixture, retained byte-for-byte; never called by persistence/restart tests.',
            },
            indent=2,
        ),
        encoding='utf-8',
        newline='\n',
    )
