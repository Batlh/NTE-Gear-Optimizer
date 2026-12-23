"""Synthetic CI-only private input data, not game values or output goldens."""

import os, sys, json, uuid
from pathlib import Path

assert os.environ.get('GITHUB_ACTIONS') == 'true'
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from nte_gear_optimizer_app.viewmodel import ComparisonViewModel
from nte_gear_optimizer_app.inventory_draft import new_record, fact
from nte_gear_optimizer_app.inventory_canonical import seal
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.console_plans import ConsolePlanStore, new_plan


def prepare(directory):
    catalog = ComparisonViewModel().catalog
    rows = []
    for i in range(2000):
        r = new_record('MODULE', catalog)
        r['id'] = str(uuid.uuid5(uuid.NAMESPACE_URL, 'NTE_SYNTHETIC_2D1_' + str(i)))
        r['native_shape_id'] = fact(
            'SHAPE_VERTICAL_2' if i in (8, 9) else 'SHAPE_HORIZONTAL_2'
        )
        r['module_type'] = fact('II')
        r['rarity'] = fact('S')
        r['enhancement_level'] = fact(20)
        r['main_stats']['STAT_ATK']['value'] = fact('42')
        r['main_stats']['STAT_HP']['value'] = fact('560')
        rows.append(seal(r))
    InventoryStore(directory, catalog, '0.29.0 Phase 2D-1 (Synthetic CI input)').commit(
        records=rows
    )
    plan = new_plan('AKANE', 'Synthetischer CI-Plan')
    ConsolePlanStore(directory).put(plan)
    return {
        'records': 2000,
        'kind': 'SYNTHETIC_VALID_INPUT_NOT_GAME_DATA',
        'plan_id': plan['id'],
        'shape': 'SHAPE_HORIZONTAL_2',
    }


if __name__ == '__main__':
    p = Path(sys.argv[1])
    assert not p.exists()
    p.mkdir(parents=True)
    print(json.dumps(prepare(p)))
