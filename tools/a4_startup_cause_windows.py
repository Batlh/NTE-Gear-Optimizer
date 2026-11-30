"""Read-only CI startup stages and thread stacks; no rendering/input changes."""

import faulthandler
from functools import wraps
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
out = Path('build/a7_startup_cause_windows').resolve()
out.mkdir(parents=True, exist_ok=False)
os.environ.update(
    NTE_TEST_MODE='smoke',
    NTE_TEST_OUTPUT=str(out),
    KIVY_NO_ARGS='1',
    KIVY_HOME=str(out / 'kivy_home'),
)
root = Path(__file__).resolve().parents[1]
metadata = root / 'BUILD_METADATA.json'
assert not metadata.exists()
with metadata.open('x', encoding='utf-8', newline='\n') as f:
    json.dump(
        {
            'test_build': True,
            'commit': os.environ['GITHUB_SHA'],
            'emulator_test_only': False,
        },
        f,
    )
    f.write('\n')
trace = (out / 'threads.txt').open('x', encoding='utf-8', newline='\n')
faulthandler.enable(trace)
faulthandler.dump_traceback_later(20, repeat=True, file=trace)
stage = (out / 'stages.jsonl').open('x', encoding='utf-8', newline='\n')
started = time.perf_counter()


def note(name, **values):
    stage.write(
        json.dumps(
            {
                'stage': name,
                'elapsed_ms': (time.perf_counter() - started) * 1000,
                **values,
            }
        )
        + '\n'
    )
    stage.flush()


def deadline():
    from PIL import ImageGrab

    ImageGrab.grab().save(out / 'deadline_desktop.png')
    note('DEADLINE_EXPIRED_NO_SUCCESS')
    faulthandler.dump_traceback(file=trace, all_threads=True)
    trace.flush()
    os._exit(2)


watchdog = threading.Timer(90, deadline)
watchdog.daemon = True
watchdog.start()
sys.path.insert(0, str(root / 'src'))
note('before_app_import')
from nte_gear_optimizer_app.app import ComparisonApp
from nte_gear_optimizer_app.variant_runtime import RenderVariantRuntime
from nte_gear_optimizer_app.variant_graphics import ScrollGraphics
from kivy.clock import Clock

note('after_app_import', maxfps=Clock._max_fps)


def observe(cls, name):
    original = getattr(cls, name)

    @wraps(original)
    def wrapper(self, *args, **kwargs):
        note(cls.__name__ + '.' + name + '.before')
        try:
            value = original(self, *args, **kwargs)
        except BaseException as error:
            note(
                cls.__name__ + '.' + name + '.error',
                kind=type(error).__name__,
                reason=str(error),
            )
            raise
        note(cls.__name__ + '.' + name + '.after')
        return value

    setattr(cls, name, wrapper)


for cls, names in [
    (ComparisonApp, ['build', 'on_start', 'smoke', 'capture_and_advance', 'on_stop']),
    (RenderVariantRuntime, ['__init__']),
]:
    for name in names:
        observe(cls, name)
note('before_constructor')
app = ComparisonApp()
note('before_run')
try:
    app.run()
finally:
    note('run_returned')
    faulthandler.cancel_dump_traceback_later()
    watchdog.cancel()
    trace.flush()
assert (out / 'smoke_result.json').exists(), 'No real smoke result'
note('SUCCESS_SOURCE_STARTUP')
