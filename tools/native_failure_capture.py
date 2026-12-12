"""Best-effort CI evidence; never requires a live application process."""

import json
import traceback


def capture_android_failure(out, adb, screenshot, app_logs, private_debug):
    captures = {}
    readers = [
        ('system_logcat.txt', lambda: adb('logcat', '-d', '-b', 'all', '-t', '12000')),
        (
            'app_exit_info.txt',
            lambda: adb(
                'shell',
                'dumpsys',
                'activity',
                'exit-info',
                'io.github.batlh.nte_gear_optimizer',
            ),
        ),
        ('failure_native_screen.png', screenshot),
        ('app_logcat.txt', app_logs),
        ('private_debug_capture.txt', lambda: str(private_debug())),
    ]
    for name, read in readers:
        try:
            data = read()
            target = out / name
            if isinstance(data, bytes):
                with target.open('xb') as stream:
                    stream.write(data)
            else:
                with target.open('x', encoding='utf-8', newline='\n') as stream:
                    stream.write(data)
            captures[name] = 'CAPTURED'
        except Exception:
            captures[name] = 'ERROR_RECORDED'
            with (out / (name + '.error')).open(
                'x', encoding='utf-8', newline='\n'
            ) as stream:
                stream.write(traceback.format_exc())
    report = {
        'status': 'COMPLETE'
        if all(v == 'CAPTURED' for v in captures.values())
        else 'PARTIAL',
        'captures': captures,
        'scope': 'Diagnostic evidence only; never changes the original test result/assertion.',
    }
    with (out / 'diagnostic_capture_report.json').open(
        'x', encoding='utf-8', newline='\n'
    ) as stream:
        stream.write(json.dumps(report, indent=2) + '\n')
    return report
