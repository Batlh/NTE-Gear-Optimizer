"""CI-only full widget/input route; OS-pointer representatives run separately.

Kivy 2.3.2 input fixture API:
https://github.com/kivy/kivy/blob/2.3.2/kivy/tests/common.py#L374
UnitTestTouch sends a MotionEvent through EventLoop and the real widget tree.
Only persistence is replaced by a counter during this geometry fixture; the
separate native planner suite exercises actual saving/recovery/reopening.
"""

import json, os, sys, random, time
from copy import deepcopy
from pathlib import Path

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
source = Path(__file__).with_name('d1_console_windows.py')
sys.argv = [str(source), '320x640', '1']
ns = {'__file__': str(source), '__name__': '_d1_exhaustive_native_helpers'}
exec(
    compile(
        source.read_text(encoding='utf-8').split('\napp = ConsoleProbe()')[0],
        str(source),
        'exec',
    ),
    ns,
)
from kivy.tests.common import UnitTestTouch
from kivy.base import EventLoop

C = ns['C']
out = ns['out']


class ExhaustiveProbe(ns['ConsoleProbe']):
    def scenarios(self):
        yield 0.5
        self.click(self.settings_button)
        yield 0.2
        yield from self.action('Inventar')
        yield from self.wait(
            lambda: self.inventory_menu.store is not None, 'Inventory loaded', 60
        )
        yield from self.action('Konsole planen')
        console = self.inventory_menu.console
        yield from self.wait(
            lambda: console.popup is not None and console.selector.rows,
            'Console loaded',
        )
        assert EventLoop.window is not None
        by_shape = {
            shape: [
                rec
                for rec in self.inventory_menu.store.records
                if console.shape(rec) == shape
            ]
            for shape in C.geometry()['shapes']
        }
        assert all(by_shape.values())
        original_save = console.save
        original_plan = deepcopy(console.plan)
        original_selected = console.selected
        original_notice = console.notice
        saves = []
        console.save = lambda: saves.append(True)
        rng = random.Random(20261223)
        combinations = [
            (mask, shape)
            for mask in C.geometry()['masks']
            for shape in C.geometry()['shapes']
        ]
        results = []
        valid_taps = invalid_taps = 0
        synthetic_uids = set()

        def motion_state():
            return [
                {
                    'uid': m.uid,
                    'device': m.device,
                    'type_id': m.type_id,
                    'is_touch': m.is_touch,
                }
                for m in EventLoop.touches
            ]

        initial_motion = motion_state()
        (out / 'initial_motion_state.json').write_text(
            json.dumps(initial_motion, indent=2) + '\n', encoding='utf-8', newline='\n'
        )
        assert not any(
            m['is_touch'] and m['type_id'] != 'hover' for m in initial_motion
        ), ('unexpected_preexisting_touch', initial_motion)
        started = time.perf_counter()
        try:
            for index in range(548):
                mask, shape = combinations[index % 48]
                base = C.new_plan('AKANE', 'Synthetic UI coverage ' + str(index))
                base['mask_id'] = mask
                chosen = by_shape[shape][0]
                used = {chosen['id']}
                if index >= 48:
                    for _ in range(rng.randrange(1, 9)):
                        other_shape = rng.choice(list(by_shape))
                        available = [
                            rec
                            for rec in by_shape[other_shape]
                            if rec['id'] not in used
                        ]
                        other = rng.choice(available)
                        places = C.possible_places(base, other['id'], other_shape)
                        if places:
                            assert C.set_piece(base, other, *rng.choice(places)) is None
                            used.add(other['id'])
                expected = set(C.possible_places(base, chosen['id'], shape))
                reached = set()
                for row in range(1, 6):
                    for col in range(1, 6):
                        console.plan = deepcopy(base)
                        console.selected = chosen['id']
                        console.refresh()
                        candidates = sorted(
                            anchor
                            for anchor in expected
                            if (row, col) in C.occupied(shape, *anchor)
                        )
                        preferred = [
                            anchor
                            for anchor in candidates
                            if min(C.occupied(shape, *anchor)) == (row, col)
                        ]
                        wanted = (
                            preferred[0]
                            if preferred
                            else candidates[0]
                            if candidates
                            else None
                        )
                        before_saves = len(saves)
                        touch = UnitTestTouch(*self.cell(row, col))
                        synthetic_uids.add(touch.uid)
                        touch.touch_down()
                        assert C.placement(console.plan, chosen['id']) is None, (
                            'early_down',
                            index,
                            row,
                            col,
                        )
                        touch.touch_up()
                        assert touch.uid not in {m.uid for m in EventLoop.touches}, (
                            'synthetic_touch_leaked',
                            touch.uid,
                            motion_state(),
                        )
                        actual = C.placement(console.plan, chosen['id'])
                        assert self.active_debug[0] is console.popup, (
                            'unexpected_menu',
                            index,
                            row,
                            col,
                        )
                        if wanted is None:
                            assert actual is None and console.plan == base
                            assert (
                                console.selected == chosen['id']
                                and len(saves) == before_saves
                            )
                            invalid_taps += 1
                        else:
                            assert (
                                actual is not None
                                and (actual['row'], actual['column']) == wanted
                            ), (index, row, col, wanted, actual)
                            assert (row, col) in C.occupied(shape, *wanted)
                            assert len(saves) == before_saves + 1
                            assert [
                                p
                                for p in console.plan['placements']
                                if p['item_id'] != chosen['id']
                            ] == base['placements']
                            reached.add(wanted)
                            valid_taps += 1
                assert reached == expected, (index, mask, shape, reached, expected)
                results.append(
                    {
                        'index': index,
                        'mask': mask,
                        'shape': shape,
                        'occupied_before': len(base['placements']),
                        'legal_anchors': len(expected),
                        'reached_anchors': len(reached),
                        'status': 'PASS',
                    }
                )
                if index % 16 == 0:
                    (out / 'exhaustive_ui_progress.json').write_text(
                        json.dumps(
                            {
                                'completed_states': len(results),
                                'valid_taps': valid_taps,
                                'invalid_taps': invalid_taps,
                                'status': 'IN_PROGRESS',
                            },
                            indent=2,
                        )
                        + '\n',
                        encoding='utf-8',
                        newline='\n',
                    )
                yield 0
        finally:
            console.save = original_save
            console.plan = original_plan
            console.selected = original_selected
            console.notice = original_notice
            console.refresh()
        assert len(results) == 548 and valid_taps + invalid_taps == 13700
        remaining_motion = motion_state()
        (out / 'final_motion_state.json').write_text(
            json.dumps(remaining_motion, indent=2) + '\n',
            encoding='utf-8',
            newline='\n',
        )
        assert not synthetic_uids & {m['uid'] for m in remaining_motion}, (
            remaining_motion
        )
        assert not any(
            m['is_touch'] and m['type_id'] != 'hover' for m in remaining_motion
        ), remaining_motion
        (out / 'exhaustive_ui_results.json').write_text(
            json.dumps(
                {
                    'status': 'PASS_REAL_KIVY_INPUT_WIDGET_ROUTE',
                    'states': len(results),
                    'empty_combinations': 48,
                    'seeded_filled_states': 500,
                    'seed': 20261223,
                    'touches': valid_taps + invalid_taps,
                    'valid_taps': valid_taps,
                    'invalid_taps': invalid_taps,
                    'route': 'UnitTestTouch MotionEvent -> EventLoop -> Window/ModalView -> real ConsoleTouchRoot/ConsoleBoard -> unchanged layout',
                    'os_pointer_scope': 'Menu opening only here; representative placement/drag OS and ADB gestures run in separate native suites',
                    'persistence_scope': 'Counter only in isolated geometry fixture, never claimed as save/recovery test',
                    'performance_scope': 'Not a native scrolling/latency measurement; isolated job to avoid contaminating those reports',
                    'elapsed_seconds': time.perf_counter() - started,
                    'cases': results,
                },
                indent=2,
            )
            + '\n',
            encoding='utf-8',
            newline='\n',
        )
        self.evidence.append(
            {'exhaustive_ui_states': 548, 'touches': 13700, 'status': 'PASS'}
        )
        yield 0.1


app = ExhaustiveProbe()
app.run()
assert app.result['status'] == 'PASS', app.result
