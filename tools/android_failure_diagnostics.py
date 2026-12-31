"""CI-only capture: preserve the primary assertion when an Android PID is gone."""

import json


def capture_android_diagnostics(ui, destination):
    result = {
        'live_app_logs_captured': False,
        'private_debug_captured': False,
        'fallback_system_log_captured': False,
        'errors': {},
    }
    try:
        log = ui.app_logs()
        result['live_app_logs_captured'] = True
    except Exception as error:
        result['errors']['live_app_log'] = str(error)
        try:
            log = ui.adb('logcat', '-d', '-t', '6000')
            result['fallback_system_log_captured'] = True
        except Exception as fallback:
            result['errors']['system_log'] = str(fallback)
            log = ''
    (destination / 'app_logcat.txt').write_text(log, encoding='utf-8', newline='\n')
    try:
        ui.collect_private_debug()
        result['private_debug_captured'] = True
    except Exception as error:
        result['errors']['private_debug'] = str(error)
    (destination / 'diagnostic_capture.json').write_text(
        json.dumps(result, indent=2) + '\n', encoding='utf-8', newline='\n'
    )
    return result
