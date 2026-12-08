from nte_gear_optimizer_app.scroll_metrics import ScrollMetrics
from nte_gear_optimizer_app.motion_phases import phase_statistics


def test_integer_position_stalls_do_not_end_active_physics_or_vsync_profile():
    now = [0.0]
    rows = []
    active = [True]
    m = ScrollMetrics(lambda event, **row: rows.append(row), 120, lambda: now[0])
    m.physics_active = lambda label: active[0]
    m.begin('1', 0, 0)
    now[0] = 0.01
    m.move('1', 0, 10)
    m.changed('step1', 20)
    m.frame()
    m.end('1')
    now[0] = 0.5
    m.physics_sample('step1', 20, True)
    m.settle()
    assert m.current is not None and not rows
    now[0] = 0.51
    m.changed('step1', 21)
    m.frame()
    active[0] = False
    m.physics_sample('step1', 21, False)
    m.settle()
    assert m.current is None and len(rows) == 1
    assert rows[0]['end_reason'] == 'PHYSICS_STOPPED_POSITION_FLIPPED'


def test_final_pending_position_must_flip_before_completion():
    rows = []
    m = ScrollMetrics(lambda event, **row: rows.append(row), 120)
    m.physics_active = lambda label: False
    m.begin('1', 0, 0)
    m.move('1', 0, 5)
    m.end('1')
    m.changed('page', 10)
    m.settle()
    assert m.current is not None
    m.frame()
    assert m.current is None and len(rows) == 1


def test_phases_do_not_bridge_stationary_or_subpixel_intervals():
    rows = [(0, 0), (0.01, 2), (0.02, 4), (0.03, 4), (0.04, 4.2), (0.05, 6), (0.06, 6)]
    p = phase_statistics(rows, 0.02, 0.06, 100)
    assert p['finger_down']['visible_intervals'] == 2
    assert p['inertia']['subpixel_or_stationary_intervals'] == 3
    assert p['inertia']['visible_intervals'] == 1
    assert p['inertia']['visible_motion_missed_slots_percent'] == 0
    assert p['last_200ms']['physics_samples'] == p['inertia']['physics_samples']
