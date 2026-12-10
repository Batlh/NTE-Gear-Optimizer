import json
from nte_gear_optimizer_app.debug_journal import DebugJournal, JSON_MARKER
from nte_gear_optimizer_app.short_report import render_short_report


def test_default_brief_preserves_old_errors_last300_and_raw_values(tmp_path):
    log = DebugJournal(tmp_path)
    try:
        raise ValueError('Expected test exception – äöüß')
    except ValueError as e:
        log.exception(e, caught=True)
    for i in range(600):
        log.emit('input', raw=str(i), normalized=str(i), field='x:UniversalPP')
    full = json.loads(
        log.report({}, {'inputs': [{'raw': '2,5', 'normalized': '2.5'}]}).split(
            JSON_MARKER
        )[1]
    )
    text = render_short_report(full)
    payload = json.loads(text.split(JSON_MARKER)[1])
    assert payload['report_mode'] == 'SHORT'
    assert len(payload['events']) == 300
    assert (
        payload['events'][0]['raw'] == '300' and payload['events'][-1]['raw'] == '599'
    )
    assert (
        len(payload['errors']) == 1
        and 'ValueError' in payload['errors'][0]['stacktrace']
    )
    assert payload['state']['inputs'][0]['raw'] == '2,5'
    assert len(text.encode('utf-8')) < 200_000


def test_real_2a3_example_is_under200k_without_erasing_error():
    # Fixture shape models the real excess: duplicated raw guide provenance.
    payload = {
        'format': 'NTE_DEBUG_V1',
        'privacy_notice': 'notice',
        'device': {'model': 'test'},
        'state': {},
        'performance_summary': {'slowest_10': []},
        'storage_failed': False,
        'events': [],
    }
    result = {
        'engine': {
            'Verdict': None,
            'OutputStatus': 'INDETERMINATE_MISSING_DEPENDENCY',
            'GuideReferenceBlock': [
                {'StatID': 'STAT_ATK', 'RawDelta': '10', 'SourceDetail': 'x' * 20_000}
                for _ in range(20)
            ],
        },
        'guide': [{'raw': 'x' * 20000} for _ in range(20)],
        'part_deltas': {'ScaleDirect': '10'},
        'errors': {},
    }
    payload['state']['result'] = result
    payload['events'] = [
        {'seq': i, 'ms': i, 'event': 'result', 'result': result} for i in range(3)
    ]
    payload['events'] += [
        {
            'seq': i,
            'ms': i,
            'event': 'touch_accepted',
            'widget': {
                'class': 'TextInput',
                'field': 'y:ScaleDirect',
                'rect': [0, 0, 50, 50],
            },
        }
        for i in range(3, 300)
    ]
    text = render_short_report(payload)
    data = json.loads(text.split(JSON_MARKER)[1])
    assert (
        data['state']['result']['engine']['OutputStatus']
        == 'INDETERMINATE_MISSING_DEPENDENCY'
    )
    assert data['state']['result']['part_deltas']['ScaleDirect'] == '10'
    assert len(text.encode('utf-8')) < 200_000


def test_phase_summary_and_old_spike_survive_last10_shortening():
    from nte_gear_optimizer_app.short_report import draw_and_phase_summary

    gestures = [
        {
            'scroll': 'step4',
            'touch_id': str(i),
            'motion_phases': {'inertia': {'visible_motion_missed_slots_percent': i}},
            'frame_profile': {
                'draw_spikes': (
                    [
                        {
                            'view': 'step4',
                            'draw_dispatch_ms': 36.9,
                            'elapsed_from_touch_ms': 361,
                        }
                    ]
                    if i == 0
                    else []
                ),
                'draw_spikes_total': int(i == 0),
            },
        }
        for i in range(20)
    ]
    r = draw_and_phase_summary(gestures)
    row = next(x for x in r['phases'] if x['phase'] == 'inertia')
    assert row['median_missed_percent'] == 9.5 and row['p90_missed_percent'] == 17
    unknown = next(x for x in r['phases'] if x['phase'] == 'finger_down')
    assert unknown['median_missed_percent'] is None and unknown['unverified'] == 20
    assert len(r['draw_spikes_over15ms']) == 1
    assert r['draw_spikes_over15ms'][0]['touch_id'] == '0'


def test_short_summary_separates_culling_and_gpu_diagnostics():
    from nte_gear_optimizer_app.short_report import draw_and_phase_summary

    values = [
        {
            'scroll': 'step4',
            'motion_phases': {'inertia': {'visible_motion_missed_slots_percent': v}},
            'frame_profile': {
                'render_variants': {'combination': combo, 'result_cull_override': cull}
            },
        }
        for v, combo, cull in [
            (0, 'STANDARD', None),
            (90, 'STANDARD', False),
            (50, 'GPU', None),
        ]
    ]
    r = draw_and_phase_summary(values)
    assert sorted(
        x['median_missed_percent'] for x in r['phases'] if x['phase'] == 'inertia'
    ) == [0, 50, 90]


def test_phase_groups_do_not_mix_enabled_and_disabled_card_observation():
    from nte_gear_optimizer_app.short_report import draw_and_phase_summary

    rows = [
        {
            'scroll': 'step4',
            'frame_profile': {
                'render_variants': {
                    'combination': 'STANDARD',
                    'draw_probe_enabled': flag,
                },
                'draw_spikes': [],
            },
            'motion_phases': {
                'finger_down': {'visible_motion_missed_slots_percent': loss}
            },
        }
        for flag, loss in [(False, 1), (True, 20)]
    ]
    result = draw_and_phase_summary(rows)
    finger = [r for r in result['phases'] if r['phase'] == 'finger_down']
    assert len(finger) == 2
    assert {r['draw_probe_enabled']: r['median_missed_percent'] for r in finger} == {
        False: 1,
        True: 20,
    }
