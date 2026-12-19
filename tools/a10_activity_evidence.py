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

    def canonical_component(component):
        owner, activity = component.split('/')
        return (
            owner + '/' + (owner + activity if activity.startswith('.') else activity)
        )

    # dumpsys can report the same HOME for both display and global focus.
    # Require EVERY record to identify exactly that resolved component;
    # a NULL, another window or contradictory resumed app still rejects it.
    focused_components = []
    for line in focus:
        match = re.search(
            r'mCurrentFocus=Window\{[^}]*?\s([A-Za-z0-9_.$]+/[A-Za-z0-9_.$]+)\}', line
        )
        focused_components.append(canonical_component(match[1]) if match else None)
    home = canonical_component(components[0]) if len(components) == 1 else None
    passed = bool(
        home
        and focused_components
        and all(component == home for component in focused_components)
        and all(package + '/' not in line for line in resumed)
    )
    return {
        'status': 'PASS' if passed else 'UNVERIFIED',
        'resolved_home_component': components,
        'focused_window': focus,
        'resumed_activity_lines': resumed,
        'scope': 'Resolved HOME must actually own the focused window; missing/NULL focus never passes. Any contradictory resumed-app evidence rejects the result.',
    }
