"""Hosted smoke of the shared UI measurement driver; no performance verdict."""

from pathlib import Path
import json, os, subprocess, sys

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
source = Path('ci/phase2d5d/run_benchmark.py')
prefix = source.read_text(encoding='utf-8').split("fixtures = OUT / 'fixtures'")[0]
prefix = prefix.replace('build/d5d_benchmark', 'build/d5d_menu_smoke')
ns = {'__file__': str(source), '__name__': '_menu_smoke_setup'}
exec(compile(prefix, str(source), 'exec'), ns)
for label in ('2D5C', 'CURRENT'):
    out = ns['OUT'] / ('menu_' + label)
    subprocess.run(
        [
            sys.executable,
            str(ns['ROOT'] / 'ci/phase2d5d/menu_windows.py'),
            str(ns['roots'][label]),
            str(out),
        ],
        cwd=ns['roots'][label],
        env=dict(os.environ, KIVY_GL_BACKEND='angle_sdl2', KIVY_NO_ARGS='1'),
        check=True,
        timeout=180,
    )
    result = json.loads((out / 'RESULT.json').read_bytes())
    assert result['status'] == 'PASS'
    print(json.dumps({'label': label, **result}))
