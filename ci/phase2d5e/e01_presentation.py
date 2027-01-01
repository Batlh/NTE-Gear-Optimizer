"""Same-byte pure presentation transition probe; native geometry is separate."""

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from random import Random
import sys
import time

p = argparse.ArgumentParser()
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
p.add_argument('--steps', type=int, default=500)
a = p.parse_args()
sys.path[:0] = [str(a.source / 'src'), str(a.source / 'tests')]
from nte_gear_optimizer_app import console_plans as C
from nte_gear_optimizer_app.console_action_snapshot import ConsoleActionSnapshot
from nte_gear_optimizer_app.console_presentation import ConsolePresentation
from nte_gear_optimizer_app.game_names import select_language
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
from test_d5c_card_reuse import stock, uncached

start = time.perf_counter()
catalog = load_extended_catalog()
data = stock(catalog, 'B')
cases = []


class Probe:
    def __init__(self):
        self.plan = C.new_plan('AKANE')
        self.original_id = self.plan['id']
        self.data = deepcopy(data)
        self.archived = set()
        self.selected = None
        self.shape = self.type = None
        self.p = ConsolePresentation(catalog)
        self.full()

    def full(self):
        rows = self.p.rows(self.plan, self.data, self.archived, self.shape, self.type)
        entries = self.p.entries(rows, self.selected)
        self.fast = ConsoleActionSnapshot(
            self.p,
            rows,
            entries,
            self.plan,
            self.data,
            self.archived,
            self.shape,
            self.type,
            self.selected,
        )
        self.entries = tuple(entries)

    def delta(self):
        self.entries, _ = self.fast.update(self.plan, self.selected)

    def place(self, index=0):
        rows = C.module_rows(self.plan, self.data, self.archived)
        for r in rows[index:] + rows[:index]:
            rec = r['record']
            if C.placement(self.plan, rec['id']):
                continue
            places = C.possible_places(self.plan, rec['id'], r['shape_id'])
            if places:
                assert C.set_piece(self.plan, rec, *places[0]) is None
                self.delta()
                return rec['id']
        return None

    def check(self, case, step=None):
        rows = C.module_rows(self.plan, self.data, self.archived, self.shape, self.type)
        entries, cards = uncached(
            rows, catalog, self.data, self.archived, self.plan, self.selected
        )
        text_mismatches = sum(x != y for x, y in zip(entries, self.entries))
        text_mismatches += abs(len(entries) - len(self.entries))
        fit_mismatches = sum(
            x['fits'] != y['fits'] for x, y in zip(rows, self.p.cached_rows)
        )
        card_mismatches = sum(cards.get(k) != self.p.cards.get(k) for k in cards)
        summary_ok = self.p.summary(
            self.plan, self.data, self.archived
        ) == C.plan_summary(self.plan, self.data, self.archived)
        result = dict(
            case=case,
            step=step,
            text_mismatches=text_mismatches,
            fit_mismatches=fit_mismatches,
            card_mismatches=card_mismatches,
            summary_equal=summary_ok,
            rows=len(rows),
        )
        result['status'] = (
            'PASS'
            if not (
                text_mismatches or fit_mismatches or card_mismatches or not summary_ok
            )
            else 'FAIL'
        )
        cases.append(result)


for fill in (False, True):
    q = Probe()
    q.place()
    if fill:
        while q.place() is not None:
            pass
    q.plan['placements'] = []
    q.full()
    q.check('E01_CLEAR_FULL' if fill else 'E01_CLEAR_ONE')
    q.plan = deepcopy(q.plan)
    q.full()
    q.check('E01_REENTER_FULL' if fill else 'E01_REENTER_ONE')
    identifier = q.place(12)
    if identifier:
        C.remove_piece(q.plan, identifier)
        q.delta()
    q.full()
    q.check(
        'E01_PLACE_REMOVE_AFTER_CLEAR_FULL'
        if fill
        else 'E01_PLACE_REMOVE_AFTER_CLEAR_ONE'
    )

q = Probe()
q.place()
previous = deepcopy(q.plan)
q.full()
assert q.plan == previous
q.check('E01_CANCEL_UNCHANGED')
for mode in (
    'NEW_COPY_BACK',
    'FILTER_BACK',
    'LANGUAGE_BACK',
    'RELOAD_RECORDS',
    'SAVE_FAILURE_RETURN',
):
    q = Probe()
    saved = deepcopy(q.plan)
    q.place()
    if mode == 'NEW_COPY_BACK':
        q.plan = C.new_plan('AKANE')
        q.full()
    elif mode == 'FILTER_BACK':
        q.type = 'UNKNOWN_TEST_FILTER'
        q.full()
        q.type = None
    elif mode == 'LANGUAGE_BACK':
        select_language('en')
        q.full()
        select_language('de')
    elif mode == 'RELOAD_RECORDS':
        q.data = deepcopy(q.data)
    q.plan = saved
    q.full()
    q.check('E01_' + mode)

for seed in (205501, 205502, 205503):
    q = Probe()
    rng = Random(seed)
    for step in range(a.steps):
        if step % 10 == 9:
            q.plan['placements'] = []
            q.full()
            action = 'CLEAR'
        elif step % 10 == 0:
            q.place(rng.randrange(700))
            action = 'PLACE'
        else:
            choice = rng.randrange(5)
            if choice == 0 and q.plan['placements']:
                C.remove_piece(q.plan, rng.choice(q.plan['placements'])['item_id'])
                q.delta()
                action = 'REMOVE'
            elif choice == 1:
                q.full()
                action = 'FULL_REFRESH'
            elif choice == 2:
                q.selected = rng.choice(q.data)['id']
                q.delta()
                action = 'SELECT'
            elif choice == 3:
                q.plan = deepcopy(q.plan)
                q.full()
                action = 'REENTER'
            else:
                q.place(rng.randrange(700))
                action = 'PLACE'
        q.check(f'E01_RANDOM_{seed}_{action}', step)

result = dict(
    test_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest().upper(),
    source=str(a.source),
    rows=700,
    seed_steps=a.steps,
    checks=len(cases),
    failed=sum(x['status'] == 'FAIL' for x in cases),
    cases=cases,
    elapsed_s=time.perf_counter() - start,
    scope='Pure row/card/summary oracle only; native pointer/geometry evidence separate',
)
a.output.parent.mkdir(parents=True, exist_ok=True)
a.output.write_text(
    json.dumps(result, ensure_ascii=False, indent=2) + '\n',
    encoding='utf-8',
    newline='\n',
)
print(json.dumps({k: v for k, v in result.items() if k != 'cases'}))
sys.exit(bool(result['failed']))
