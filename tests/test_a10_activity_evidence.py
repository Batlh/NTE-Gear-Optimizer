"""Background proof must identify actual HOME, not merely an absent app line."""

from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from a10_activity_evidence import home_focus_evidence

HOME = 'com.example.launcher/.Home'
FOCUS = '  mCurrentFocus=Window{abc u0 com.example.launcher/.Home}'
APP = 'io.github.batlh.nte_gear_optimizer'


@pytest.mark.parametrize(
    'activities',
    [
        'mResumedActivity: ActivityRecord{a com.example.launcher/.Home}',
        'topResumedActivity=ActivityRecord{a com.example.launcher/.Home}',
        '',
    ],
)
def test_actual_home_focus_handles_activity_dump_versions(activities):
    assert home_focus_evidence(HOME, FOCUS, activities, APP)['status'] == 'PASS'


@pytest.mark.parametrize(
    'home,focus,activities',
    [
        ('', FOCUS, ''),
        (HOME, '', ''),
        (HOME, 'mCurrentFocus=null', ''),
        (HOME, 'mCurrentFocus=Window{abc u0 ' + APP + '/.App}', ''),
        (HOME, FOCUS, 'topResumedActivity=ActivityRecord{a ' + APP + '/.App}'),
        (HOME, 'mCurrentFocus=Window{abc u0 other.application/.Other}', ''),
    ],
)
def test_missing_or_conflicting_evidence_is_never_pass(home, focus, activities):
    assert home_focus_evidence(home, focus, activities, APP)['status'] == 'UNVERIFIED'


def test_root_back_reads_global_window_focus_not_windows_only_subsection():
    import ast

    root = Path(__file__).resolve().parents[1]
    tree = ast.parse(
        (root / 'tools/a10_controls_android.py').read_text(encoding='utf-8')
    )
    reads = [
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == 'windows' for t in n.targets)
    ]
    assert len(reads) == 1
    assert [ast.literal_eval(a) for a in reads[0].value.args] == [
        'shell',
        'dumpsys',
        'window',
    ]


def test_duplicate_display_and_global_focus_are_same_resolved_home():
    focus = (
        FOCUS
        + '\n'
        + FOCUS.replace('abc', 'def').replace('/.Home', '/com.example.launcher.Home')
    )
    assert home_focus_evidence(HOME, focus, '', APP)['status'] == 'PASS'


@pytest.mark.parametrize(
    'other',
    [
        'mCurrentFocus=null',
        'mCurrentFocus=Window{x u0 other.application/.Other}',
        'mCurrentFocus=Window{x u0 com.example.launcher/.NotHome}',
    ],
)
def test_any_conflicting_second_focus_rejects_duplicate_home(other):
    assert (
        home_focus_evidence(HOME, FOCUS + '\n' + other, '', APP)['status']
        == 'UNVERIFIED'
    )
