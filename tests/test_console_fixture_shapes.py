import importlib.util
import json
from pathlib import Path
import pytest
from nte_gear_optimizer_app.inventory_draft import new_record, fact
from nte_gear_optimizer_app.inventory_canonical import seal
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.console_plans import geometry
from nte_gear_optimizer_app.viewmodel import ComparisonViewModel


def test_fixture_identity_uses_verified_page_and_never_visible_card_name(tmp_path):
    source = Path(__file__).parents[1] / 'tools/console_fixture_shapes.py'
    spec = importlib.util.spec_from_file_location('d5_fixture_shapes', source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    catalog = ComparisonViewModel().catalog
    record = new_record('MODULE', catalog)
    record['native_shape_id'] = fact('SHAPE_HORIZONTAL_2')
    record = seal(record)
    store = InventoryStore(tmp_path, catalog, 'SYNTHETIC_TEST')
    store.commit(records=[record])
    row = {'id': record['id'], 'name': 'changed card wording without shape name'}
    assert module.shape_name(row, tmp_path, geometry()['shapes']) == 'Waagerecht 2'
    with pytest.raises(AssertionError):
        module.shape_name({'id': 'missing'}, tmp_path, geometry()['shapes'])
    pointer = json.loads(store.path.read_bytes())
    page = tmp_path / 'inventory/commits' / pointer['commit_id'] / 'part_000001.json'
    page.write_bytes(page.read_bytes() + b' ')
    with pytest.raises(AssertionError):
        module.shape_name(row, tmp_path, geometry()['shapes'])
