"""The real native-test fixture must pass the unchanged inventory contract."""

import runpy
from pathlib import Path
import re
from nte_gear_optimizer_app.console_plans import ConsolePlanStore
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.viewmodel import ComparisonViewModel
from nte_gear_optimizer_app.inventory_codec import fact_value


def test_native_fixture_2000_valid_uuid4_twelve_shapes_and_full_console_inputs(
    tmp_path,
):
    ns = runpy.run_path(str(Path(__file__).parents[1] / 'tools/d1_prepare_fixture.py'))
    before = list(tmp_path.iterdir())
    assert before == []
    result = ns['prepare'](tmp_path)
    store = InventoryStore(
        tmp_path, ComparisonViewModel().catalog, 'fixture-check'
    ).load()
    assert len(store.records) == 2000 and not store.deferred and not store.read_only
    pattern = re.compile(
        r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$'
    )
    assert all(pattern.fullmatch(r['id']) for r in store.records)
    assert len({fact_value(r['native_shape_id']) for r in store.records}) == 12
    assert len({r['id'] for r in store.records}) == 2000
    assert ConsolePlanStore(tmp_path).load().current_id == result['plan_id']
