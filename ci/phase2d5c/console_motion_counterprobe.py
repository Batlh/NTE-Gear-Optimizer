"""One exact legacy case; add only real OS hover motion before its first press."""

import hashlib
import json
import os
from pathlib import Path
import sys

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
source = Path('tools/d1_console_windows.py').resolve()
# Match direct execution from tools/ without importing or altering its helpers.
sys.path.insert(0, str(source.parent))
before = source.read_bytes()
text = before.decode('utf-8')
old = '        Clock.schedule_once(lambda _: super(ConsoleProbe, self).click(widget), 0.2)'
new = '''        # A window moved under the stationary OS pointer can leave SDL's
        # cached logical mouse position unchanged. Send actual hover motion,
        # without pressing, before the existing observed-motion press guard.
        Clock.schedule_once(lambda _: pointer(x + 4, y), 0.1)
        Clock.schedule_once(lambda _: super(ConsoleProbe, self).click(widget), 0.2)'''
assert text.count(old) == 1
sys.argv = [str(source), '320x640', '1']
out = Path('build/d5c_motion_counterprobe')
out.mkdir(parents=True, exist_ok=False)
try:
    exec(compile(text.replace(old, new), str(source), 'exec'), {'__name__': '__main__', '__file__': str(source)})
finally:
    assert source.read_bytes() == before
    (out / 'PROVENANCE.json').write_text(json.dumps({
        'original_driver_sha256': hashlib.sha256(before).hexdigest(),
        'source_unchanged': True, 'case': '320x640 / font1',
        'only_change': 'actual OS hover4px before unchanged observed-motion guard and first press',
        'assertions_unchanged': True, 'deadlines_unchanged': True,
        'synthetic_touch_dispatch': False,
    }, indent=2) + '\n', encoding='utf-8', newline='\n')
