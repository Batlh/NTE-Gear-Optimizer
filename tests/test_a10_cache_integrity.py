"""Order-scoped cache tests; no network, native app, or user files."""

import importlib.util
import json
from pathlib import Path
import sys

import pytest


@pytest.fixture
def cache(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location(
        'cache_integrity', root / '.github/scripts/a10_cache_integrity.py'
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.chdir(tmp_path)
    downloads = tmp_path / 'downloads'
    downloads.mkdir()
    (downloads / 'known.bin').write_bytes(b'known pinned download')
    module.ROOTS = {'fixture': str(downloads)}
    for key, value in {
        'GITHUB_ACTIONS': 'true',
        'NTE_TEST_BUILD': '1',
        'NTE_CACHE_SCOPE': 'nte-2D-5B-x86_64-frozen-configuration',
        'NTE_ANDROID_ABI': 'x86_64',
        'NTE_CACHE_HIT': 'false',
    }.items():
        monkeypatch.setenv(key, value)

    def run(mode):
        monkeypatch.setattr(sys, 'argv', ['cache_integrity', mode])
        return module.main()

    return run, downloads


def test_cold_record_and_exact_hit(cache, monkeypatch):
    run, _ = cache
    run('verify')
    run('record')
    monkeypatch.setenv('NTE_CACHE_HIT', 'true')
    run('verify')


@pytest.mark.parametrize(
    'bad', ['scope', 'abi', 'content', 'missing', 'extra', 'release']
)
def test_invalid_cache_stops_before_use(cache, monkeypatch, bad):
    run, downloads = cache
    run('record')
    monkeypatch.setenv('NTE_CACHE_HIT', 'true')
    if bad == 'scope':
        monkeypatch.setenv('NTE_CACHE_SCOPE', 'nte-2D-5B-x86_64-other-configuration')
    elif bad == 'abi':
        monkeypatch.setenv('NTE_ANDROID_ABI', 'arm64-v8a')
    elif bad == 'content':
        (downloads / 'known.bin').write_bytes(b'corrupted')
    elif bad == 'missing':
        (downloads / 'known.bin').rename(downloads.parent / 'preserved.bin')
    elif bad == 'extra':
        (downloads / 'unexpected.bin').write_bytes(b'unverified')
    elif bad == 'release':
        monkeypatch.delenv('NTE_TEST_BUILD', raising=False)
    with pytest.raises(AssertionError):
        run('verify')


def test_scope_uses_frozen_restore_key_after_spec_is_generated():
    root = Path(__file__).resolve().parents[1]
    workflow = (root / '.github/workflows/app.yml').read_text(encoding='utf-8')
    scopes = [
        line.strip() for line in workflow.splitlines() if 'NTE_CACHE_SCOPE:' in line
    ]
    assert (
        scopes
        == ['NTE_CACHE_SCOPE: ${{ steps.android-cache.outputs.cache-primary-key }}'] * 3
    )
    assert 'restore-keys' not in workflow
    assert "steps.cache-verify.outcome == 'success'" in workflow


@pytest.mark.parametrize(
    'scope',
    [
        'nte-2D-5-x86_64-frozen-configuration',
        'nte-2D-4-x86_64-frozen-configuration',
        'nte-2D-2-x86_64-frozen-configuration',
        'nte-2C-3b-x86_64-frozen-configuration',
    ],
)
def test_prior_order_is_rejected_even_on_cache_miss(cache, monkeypatch, scope):
    run, _ = cache
    monkeypatch.setenv('NTE_CACHE_SCOPE', scope)
    with pytest.raises(AssertionError):
        run('verify')
