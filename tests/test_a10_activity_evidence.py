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
