"""Byte identity of frozen sources, plus explicitly unchanged scroll physics."""

from pathlib import Path
import hashlib, json


def test_frozen_sources_are_byte_equal_except_exactly_pinned_scope_fixes():
    root = Path(__file__).parents[1]
    policy = json.loads((root / 'ci/phase2d5d/PROTECTED_BOUNDARY.json').read_bytes())
    bound = json.loads((root / 'ci/phase2d5d/BASELINE_FILES.json').read_bytes())['2D5C']
    assert policy['baseline_commit'] == '396a8a80f60e4c0dce03d3fb29be451deccfc398'
    assert (
        bound['frozen_archive_sha256']
        == '3A028A979F360673DC0483C9F05406629639499A344F466FFBC772B6EB9AE581'
    )
    assert set(policy['authorized_exception']) == {
        'src/nte_gear_optimizer_app/inventory_store.py',
        'src/nte_gear_optimizer_app/comparison_storage.py',
    }
    assert set(policy['authorized_fix_sha256']) == set(policy['authorized_exception'])
    for name, expected in policy['authorized_fix_sha256'].items():
        assert (
            hashlib.sha256((root / name).read_bytes()).hexdigest().upper() == expected
        ), name
    assert len(policy['paths']) == 225
    for name in policy['paths']:
        if name in policy['authorized_exception']:
            continue
        assert (
            hashlib.sha256((root / name).read_bytes()).hexdigest().upper()
            == bound['files'][name]
        ), name
