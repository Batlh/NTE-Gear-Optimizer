"""A complete requested A/B session must retain its initial baseline summary."""

from nte_gear_optimizer_app.scroll_metrics import ScrollMetrics


def test_full_device_ab_session_keeps_each_combination_and_area_summary():
    now = [0.0]
    metric = ScrollMetrics(lambda *a, **k: None, 120, lambda: now[0])

    class Profile:
        combo = 'BASELINE'

        def begin(self):
            pass

        def finish(self):
            return {
                'render_variants': {
                    'combination': self.combo,
                    'timing_perturbed': False,
                }
            }

    metric.profile = Profile()
    combinations = [
        'BASELINE',
        'vsync_only',
        'gpu_finish',
        'opaque_background',
        'scissor',
        'flat_surfaces',
        'cull_offscreen',
        'RENDER_COMBO',
        'ALL_COMBO',
    ]
    for combination in combinations:
        metric.profile.combo = combination
        for area in ['step2', 'step4', 'selector:Ark']:
            for attempt in range(5):
                metric.begin(f'{combination}:{area}:{attempt}', 0, 0)
                now[0] += 0.01
                metric.move(metric.current['touch_id'], 0, 5)
                metric.changed(area, 0)
                metric.frame()
                now[0] += 0.01
                metric.changed(area, 10)
                metric.frame()
                metric.finish()
    groups = metric.summary()['by_variant_view']
    assert {(x['combination'], x['scroll']) for x in groups} == {
        (c, a) for c in combinations for a in ['step2', 'step4', 'selector:Ark']
    }
    assert all(x['gesture_count'] == 5 for x in groups)
