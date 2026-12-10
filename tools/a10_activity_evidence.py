"""Read-only Android HOME/focus evidence; empty data never passes."""

import re


def home_focus_evidence(resolved, windows, activities, package):
    components = [
        line.strip()
        for line in resolved.splitlines()
        if re.fullmatch(r'[A-Za-z0-9_.$]+/[A-Za-z0-9_.$]+', line.strip())
    ]
    focus = [line.strip() for line in windows.splitlines() if 'mCurrentFocus=' in line]
    resumed = [
        line.strip()
        for line in activities.splitlines()
        if 'mResumedActivity:' in line or 'topResumedActivity=' in line
    ]
    home = components[0].split('/')[0] if len(components) == 1 else None
    passed = bool(
        home
        and len(focus) == 1
        and home + '/' in focus[0]
        and package + '/' not in focus[0]
        and all(package + '/' not in line for line in resumed)
    )
    return {
        'status': 'PASS' if passed else 'UNVERIFIED',
        'resolved_home_component': components,
        'focused_window': focus,
        'resumed_activity_lines': resumed,
        'scope': 'Resolved HOME must actually own the focused window; missing/NULL focus never passes. Any contradictory resumed-app evidence rejects the result.',
    }
