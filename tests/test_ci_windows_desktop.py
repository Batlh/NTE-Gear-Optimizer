"""CI setup must never operate on a local desktop."""

import importlib.util
from pathlib import Path
import pytest

P = Path(__file__).parents[1] / 'ci/phase2d4/windows_desktop.py'
S = importlib.util.spec_from_file_location('ci_desktop', P)
M = importlib.util.module_from_spec(S)
S.loader.exec_module(M)


def test_tall_and_wide_app_viewports_require_room_for_desktop_chrome():
    assert not M.adequate(1024, 768)
    assert not M.adequate(1280, 900)
    assert M.adequate(1920, 1080)


def test_local_session_is_rejected_before_any_display_api(monkeypatch):
    monkeypatch.setenv('GITHUB_ACTIONS', 'false')
    with pytest.raises(AssertionError, match='CI Windows only'):
        M.prepare_ci_desktop()
