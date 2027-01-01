"""Stricter final native evidence never substitutes an older same-source build."""

import importlib.util
from pathlib import Path
import pytest

source = Path(__file__).parents[1] / 'tools/native_probe_binding.py'
spec = importlib.util.spec_from_file_location('d5e_binding', source)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
SHA = 'a' * 40


def test_final_current_checkout_requires_exact_producer():
    assert (
        module.required_commit(
            {'head_commit': {'message': 'Phase 2D-5e final: all'}},
            {'GITHUB_SHA': SHA},
            SHA,
        )
        == SHA
    )
    assert module.artifact_commit_matches({'workflow_run': {'head_sha': SHA}}, SHA)
    assert not module.artifact_commit_matches(
        {'workflow_run': {'head_sha': 'b' * 40}}, SHA
    )
    assert not module.artifact_commit_matches({}, SHA)


def test_preliminary_and_explicit_red_checkouts_keep_byte_binding():
    event = {'head_commit': {'message': 'Phase 2D-5e final: all'}}
    assert module.required_commit(event, {'GITHUB_SHA': SHA}, 'b' * 40) is None
    assert (
        module.required_commit(
            {'head_commit': {'message': 'CI target 2D-5: probe'}},
            {'GITHUB_SHA': SHA},
            SHA,
        )
        is None
    )
    assert module.artifact_commit_matches({}, None)


def test_final_invalid_commit_is_rejected():
    with pytest.raises(ValueError):
        module.required_commit(
            {'head_commit': {'message': 'Phase 2D-5e final: all'}},
            {'GITHUB_SHA': 'bad'},
            'bad',
        )
