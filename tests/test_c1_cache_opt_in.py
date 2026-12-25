"""Cache execution must fail closed unless the test workflow opts in."""

from pathlib import Path
import re


def test_all_cache_steps_have_explicit_test_build_gate():
    root = Path(__file__).resolve().parents[1]
    for path in (root / '.github/workflows').glob('*.yml'):
        content = path.read_text(encoding='utf-8')
        jobs = re.split(r'^  (?=[a-zA-Z0-9_-]+:\s*$)', content, flags=re.M)[1:]
        for job in jobs:
            if 'uses: actions/cache/' not in job:
                continue
            assert "NTE_TEST_BUILD: '1'" in job, path
            for step in re.split(r'^      - ', job, flags=re.M)[1:]:
                if 'uses: actions/cache/' in step:
                    assert "env.NTE_TEST_BUILD == '1'" in step, (path, step)
            assert 'restore-keys' not in job
            assert 'nte-2A-10-' not in job
            assert 'nte-2D-1c-' in job


def test_cache_validator_scope_matches_current_order():
    root = Path(__file__).resolve().parents[1]
    script = (root / '.github/scripts/a10_cache_integrity.py').read_text(
        encoding='utf-8'
    )
    assert "scope.startswith('nte-2D-1c-')" in script
    assert "scope.startswith('nte-2C-1-')" not in script
