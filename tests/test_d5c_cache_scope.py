"""A new order must reject the earlier order rather than broaden its allowlist."""

import importlib.util
from pathlib import Path
import sys

import pytest


@pytest.mark.parametrize(
    'scope,allowed',
    [
        ('nte-2D-5C-x86_64-prior', False),
        ('nte-2D-5D-x86_64-prior', False),
        ('nte-2D-5E-x86_64-current', True),
    ],
)
def test_cache_order_boundary_remains_exact(tmp_path, monkeypatch, scope, allowed):
    source = Path(__file__).parents[1] / '.github/scripts/a10_cache_integrity.py'
    spec = importlib.util.spec_from_file_location('d5c_cache_guard', source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.chdir(tmp_path)
    for key, value in {
        'GITHUB_ACTIONS': 'true',
        'NTE_TEST_BUILD': '1',
        'NTE_CACHE_SCOPE': scope,
        'NTE_ANDROID_ABI': 'x86_64',
        'NTE_CACHE_HIT': 'false',
    }.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(sys, 'argv', [str(source), 'verify'])
    if allowed:
        module.main()
    else:
        with pytest.raises(AssertionError):
            module.main()
