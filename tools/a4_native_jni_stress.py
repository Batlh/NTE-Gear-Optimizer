"""Bounded real numeric/locale repro on the SAME diagnostic APK, not a pass gate."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

assert os.environ.get('GITHUB_ACTIONS') == 'true'
out = Path('build/a7_native_jni_repro')
out.mkdir(parents=True, exist_ok=False)
probe = json.loads(Path('build/a3_probe_apk.json').read_text(encoding='utf-8'))
runtime = probe['metadata']['commit']
apk_hash = hashlib.sha256(Path(probe['apk']).read_bytes()).hexdigest().upper()
assert runtime == 'a2cb21897e58fa114620b1fab237554404065b3d'
assert apk_hash == 'A5C1104AB236D96EE79027B6E1F59C8A7A926B7D47C930FBB65AFD83B834145E'
assert probe['test_driver_commit'] == os.environ['GITHUB_SHA']
assert probe['metadata']['emulator_test_only'] is True
assert subprocess.check_output(['adb', 'get-serialno'], text=True).startswith(
    'emulator-'
)
records = []
result = {'status': 'PENDING', 'product_pass': False}


def capture(stage):
    trace = subprocess.run(
        [
            'adb',
            'exec-out',
            'run-as',
            'io.github.batlh.nte_gear_optimizer',
            'cat',
            'files/nte_debug/logs/native_fault_trace.txt',
        ],
        capture_output=True,
    )
    if trace.returncode == 0:
        (stage / 'native_fault_trace.txt').write_bytes(trace.stdout)
    logs = subprocess.check_output(['adb', 'logcat', '-d'])
    (stage / 'postmortem_logcat.txt').write_bytes(logs)
    (stage / 'native_window.png').write_bytes(
        subprocess.check_output(['adb', 'exec-out', 'screencap', '-p'])
    )
    return trace.stdout, logs


def run(script, destination):
    started = time.monotonic()
    process = subprocess.run([sys.executable, script], check=False)
    destination.mkdir(parents=True, exist_ok=False)
    trace, logs = capture(destination)
    native_abort = b'JNI DETECTED ERROR IN APPLICATION' in logs
    python_stack = b'File "' in trace
    row = {
        'script': script,
        'return_code': process.returncode,
        'elapsed_seconds': round(time.monotonic() - started, 3),
        'native_jni_abort': native_abort,
        'python_stack_present': python_stack,
    }
    records.append(row)
    return row


try:
    # Real unmodified preflight: install, selectors, keyboard and source proof.
    # Never fabricate core_touch_result.json or keyboard_setup.json.
    first = run('tools/test_android_touch.py', out / 'preflight')
    if first['return_code']:
        result['status'] = 'PREFLIGHT_FAILURE_UNRESOLVED'
    else:
        for index in range(1, 4):
            folder = out / ('attempt_' + str(index).zfill(2))
            row = run('tools/a7_numbers_android.py', folder)
            source = Path('build/a7_numbers_android')
            if source.exists():
                target = folder / 'original_numeric_evidence'
                assert source.resolve().is_relative_to(Path('build').resolve())
                assert target.resolve().is_relative_to(out.resolve())
                source.rename(target)  # Keep every byte; nothing is deleted.
            if row['return_code']:
                result['status'] = (
                    'REPRODUCED_NATIVE_JNI_ABORT_WITH_PYTHON_STACK'
                    if row['native_jni_abort'] and row['python_stack_present']
                    else 'NUMERIC_FAILURE_NEEDS_CAUSE_ANALYSIS'
                )
                break
        else:
            result['status'] = 'NOT_REPRODUCED_IN_3_NUMERIC_CYCLES'
finally:
    result.update(
        {
            'records': records,
            'runtime_source': runtime,
            'driver_source': os.environ['GITHUB_SHA'],
            'apk_sha256': apk_hash,
            'product_pass': False,
            'scope': 'Diagnosis only. All original numeric fixtures/assertions retained. Even three passes do not resolve the confirmed earlier abort or permit promotion.',
        }
    )
    with (out / 'result.json').open('x', encoding='utf-8', newline='\n') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
assert result['status'] in (
    'REPRODUCED_NATIVE_JNI_ABORT_WITH_PYTHON_STACK',
    'NOT_REPRODUCED_IN_3_NUMERIC_CYCLES',
), result
