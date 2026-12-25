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
        assert actual == expected
        assert new_summary == summary
        observations.append(
            {
                'state': state,
                'old_ms': old_ms,
                'new_ms': new_ms,
                'rows': len(actual),
                'equal': True,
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
