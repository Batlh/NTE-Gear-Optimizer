"""No browser launch: exact pinned observer patch across two suites in one CI job."""

import ast
import hashlib
import json
from pathlib import Path
import re
from types import SimpleNamespace
import pytest


def test_observer_patch_is_exact_restored_between_suites_and_rejects_other_bytes(
    tmp_path,
):
    source = Path(__file__).parents[1] / 'tools/test_web_browser.py'
    tree = ast.parse(source.read_text(encoding='utf-8'))
    node = next(
        n
        for n in tree.body
        if isinstance(n, ast.FunctionDef)
        and n.name == 'prevent_test_driver_style_injection'
    )
    package = tmp_path / 'playwright'
    driver = package / 'driver/package'
    driver.mkdir(parents=True)
    target = driver / 'screenshotter.js'
    original = b'prefix; const syncAnimations = this._page.delegate.shouldToggleStyleSheetToSyncAnimations(); suffix;'
    target.write_bytes(original)
    out = tmp_path / 'first'
    out.mkdir()
    scope = dict(
        Path=Path,
        playwright=SimpleNamespace(__file__=str(package / '__init__.py')),
        re=re,
        json=json,
        hashlib=hashlib,
        out=out,
    )
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), 'exec'), scope)
    run = scope['prevent_test_driver_style_injection']
    run()
    patched = target.read_bytes()
    assert patched == original.replace(
        b'const syncAnimations = this._page.delegate.shouldToggleStyleSheetToSyncAnimations();',
        b'const syncAnimations = false;',
    )

    # Exact guard rejects a second unrecognized invocation until the suite
    # explicitly restores the verified original, as its finally block does.
    second = tmp_path / 'second'
    second.mkdir()
    scope['out'] = second
    with pytest.raises(AssertionError):
        run()
    fix = json.loads((out / 'PLAYWRIGHT_OBSERVER_FIX.json').read_bytes())
    assert hashlib.sha256(target.read_bytes()).hexdigest() == fix['sha256_after']
    assert hashlib.sha256(original).hexdigest() == fix['sha256_before']
    target.write_bytes(original)
    run()
    assert (second / 'PLAYWRIGHT_DRIVER_ORIGINAL.js').read_bytes() == original
    assert target.read_bytes() == patched
    target.write_bytes(patched + b'changed driver')
    third = tmp_path / 'third'
    third.mkdir()
    scope['out'] = third
    with pytest.raises(AssertionError):
        run()
    assert not (third / 'PLAYWRIGHT_DRIVER_ORIGINAL.js').exists()
