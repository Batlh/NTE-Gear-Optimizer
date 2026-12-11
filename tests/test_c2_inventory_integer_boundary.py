"""Technical byte budgets must not invent an enhancement-level hard cap."""

import json
from pathlib import Path
import pytest
from nte_gear_optimizer_app import inventory_codec as I
from nte_gear_optimizer_app.inventory_canonical import (
    canonical,
    seal,
    integer_token,
    integer_text,
)
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
from nte_gear_optimizer_app.inventory_store import InventoryStore


@pytest.mark.parametrize('digits', [11, 5000])
def test_large_nonnegative_integer_within_record_budget_kept_with_warning(
    tmp_path, digits
):
    catalog = load_extended_catalog()
    root = (
        Path(__file__).parent
        / 'fixtures/inventory_2c2/inventory_examples/01_module.json'
    )
    doc = json.loads(root.read_bytes())
    value = integer_token('9' * digits)
    doc['records'][0]['enhancement_level']['value'] = value
    doc['records'][0] = seal(doc['records'][0])
    assert len(canonical(doc['records'][0])) <= 8192
    result = I.validate_file(canonical(doc), catalog=catalog)
    assert (
        not result['rejected']
        and integer_text(result['records'][0]['enhancement_level']['value'])
        == '9' * digits
    )
    assert 'INV-V10' in {
        w['code'] for row in result['diagnostics'].values() for w in row
    }
    store = InventoryStore(tmp_path, catalog, 'test')
    store.apply_import(store.plan_import(canonical(doc)), {})
    loaded = InventoryStore(tmp_path, catalog, 'test').load()
    assert integer_text(loaded.records[0]['enhancement_level']['value']) == '9' * digits
    assert (
        json.loads(loaded.export()[0], parse_int=integer_token)['records'][0][
            'enhancement_level'
        ]['value']
        == value
    )
