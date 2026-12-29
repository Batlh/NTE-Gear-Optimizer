from copy import deepcopy
from time import perf_counter
import json
from pathlib import Path
from console_2d2_reference import entries as old_entries
from nte_gear_optimizer_app.console_presentation import ConsolePresentation
from nte_gear_optimizer_app import console_plans as C
from nte_gear_optimizer_app.inventory_canonical import seal
from nte_gear_optimizer_app.inventory_draft import fact
from test_console_plans import item


def test_2024_rows_old_new_all_states_and_invalidation(tmp_path):
    shapes = list(C.geometry()['shapes'])
    records = [seal(item(str(i), shapes[i % len(shapes)])) for i in range(2024)]
    plan = C.new_plan('AKANE')
    cache = ConsolePresentation()
    observations = []
    for state in [
        'initial',
        'selected',
        'placed',
        'removed',
        'edited',
        'imported',
        'archived',
        'restored',
        'filtered',
    ]:
        archived = set()
        if state == 'placed':
            record = records[0]
            places = C.possible_places(plan, record['id'], shapes[0])
            assert places
            C.set_piece(plan, record, *places[0])
        if state == 'removed':
            plan['placements'] = []
        if state == 'edited':
            records[0] = deepcopy(records[0])
            records[0]['main_stats']['STAT_ATK']['value'] = fact('123.5')
            records[0] = seal(records[0])
        if state == 'imported':
            records[-1] = seal(item('new-import', shapes[1]))
        if state == 'archived':
            archived = {records[0]['id']}
        shape_filter = shapes[0] if state == 'filtered' else None
        selected = records[0]['id'] if state == 'selected' else None
        started = perf_counter()
        expected_rows = C.module_rows(plan, records, archived, shape_filter)
        expected = old_entries(expected_rows, plan, selected)
        summary = C.plan_summary(plan, records, archived)
        old_ms = (perf_counter() - started) * 1000
        started = perf_counter()
        rows = cache.rows(plan, records, archived, shape_filter)
        actual = cache.entries(rows, selected)
        new_summary = cache.summary(plan, records, archived)
        new_ms = (perf_counter() - started) * 1000
        # Phase2D5 step4 explicitly replaces the old label format with cards.
        # Preserve identities/order, placements, all statuses and original stats.
        assert [identifier for _, identifier in actual] == [
            identifier for _, identifier in expected
        ]
        assert rows == expected_rows
        from nte_gear_optimizer_app.inventory_canonical import display_number
        from nte_gear_optimizer_app.inventory_codec import fact_value

        for row, (label, identifier), (old_label, _) in zip(rows, actual, expected):
            record = row['record']
            data = cache.cards[identifier]
            source_shape = C.geometry()['shapes'][row['shape_id']]
            assert data['shape'] == source_shape['cells']
            assert data['accessible_shape'] == source_shape['name']
            for stat, text in [('STAT_ATK', 'ANG'), ('STAT_HP', 'LP')]:
                value = fact_value(record['main_stats'][stat]['value'])
                rendered = (
                    text
                    + ' '
                    + ('unbekannt' if value is None else display_number(value))
                )
                assert rendered in label and rendered in old_label
            for status in [
                'im Plan',
                'passt noch',
                'kein Platz',
                'Gewählt',
                'hier ausgerüstet',
            ]:
                assert (status in old_label) == (status in label)
        assert new_summary == summary
        observations.append(
            {
                'state': state,
                'old_ms': old_ms,
                'new_ms': new_ms,
                'rows': len(actual),
                'same_ids_order_stats_status_and_summary': True,
                'label_format_changed_per_2d5_step4': True,
            }
        )
    (tmp_path / 'presentation_times.json').write_text(
        json.dumps(observations, indent=2) + '\n', encoding='utf-8', newline='\n'
    )
    import os

    target = os.environ.get('NTE_D2_PRESENTATION_PROOF')
    if target:
        Path(target).write_text(
            json.dumps(observations, indent=2) + '\n', encoding='utf-8', newline='\n'
        )
