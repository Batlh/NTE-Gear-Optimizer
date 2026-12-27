"""13,700 tap cells: same accepted 548 scenarios, native model and Web adapter."""

import hashlib
import json
import random
from copy import deepcopy
from types import SimpleNamespace
from nte_gear_optimizer_app import console_plans as C
from nte_gear_optimizer_app.console_web import WebConsole
from nte_gear_optimizer_app.inventory_canonical import seal
from test_console_plans import item


def run():
    rng = random.Random(20261223)
    shapes = list(C.geometry()['shapes'])
    combinations = [(m, s) for m in C.geometry()['masks'] for s in shapes]
    vectors = []
    for index in range(548):
        mask, shape = combinations[index % 48]
        plan = C.new_plan()
        plan['id'] = 'deterministic'
        plan['mask_id'] = mask
        records = []
        if index >= 48:
            for other in range(rng.randrange(1, 9)):
                other_shape = rng.choice(shapes)
                record = seal(item('other' + str(other), other_shape))
                records.append(record)
                places = C.possible_places(plan, record['id'], other_shape)
                if places:
                    assert C.set_piece(plan, record, *rng.choice(places)) is None
        chosen = seal(item('chosen', shape))
        records.append(chosen)
        storage = SimpleNamespace(
            directory='/unused',
            inventory=SimpleNamespace(
                records=records, archived=set(), checksum_matches=None
            ),
            vm=SimpleNamespace(catalog={}),
        )
        console = WebConsole(storage)
        console.store.plans = [deepcopy(plan)]
        console.store.current_id = plan['id']
        console.selected = 'chosen'
        # State computes no totals for arbitrary fixture catalog: no placements' display names needed.
        storage.vm.catalog = {'Stats': []}
        original = console.presentation.summary
        console.presentation.summary = lambda *args, **kwargs: (
            original(*args, **kwargs) | {'totals': []}
        )
        mapping = console.state()['tap_places']
        native = C.tap_places(plan, 'chosen', shape)
        for r in range(1, 6):
            for c in range(1, 6):
                actual = mapping.get(f'{r},{c}')
                expected = native.get((r, c))
                assert actual == (list(expected) if expected is not None else None)
                vectors.append([index, r, c, actual])
    assert len(vectors) == 13700
    return {
        'vectors': len(vectors),
        'sha256': hashlib.sha256(
            json.dumps(vectors, sort_keys=True, separators=(',', ':')).encode()
        ).hexdigest(),
    }
