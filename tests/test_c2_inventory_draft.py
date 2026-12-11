"""Form state tests without Kivy, IME or local windows."""

from copy import deepcopy
import pytest
from nte_gear_optimizer_app.inventory_draft import RecordDraft, new_record, fact, stat
from nte_gear_optimizer_app.inventory_fields import fields
from nte_gear_optimizer_app.inventory_codec import (
    validate_record,
    InventoryError,
    fact_value,
)
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog


@pytest.fixture(scope='module')
def catalog():
    return load_extended_catalog()


@pytest.mark.parametrize('kind', ['MODULE', 'CARTRIDGE', 'ARK'])
def test_unknown_form_is_valid_without_silent_zero(catalog, kind):
    r = new_record(kind, catalog)
    checked, warnings = RecordDraft(r, catalog).validated()
    assert checked['id'] == r['id'] and warnings
    descriptors = fields(r, catalog)
    assert descriptors
    if kind == 'MODULE':
        assert checked['main_stats']['STAT_ATK']['value']['state'] == 'UNKNOWN'
        assert checked['main_stats']['STAT_HP']['value']['value'] is None
    assert all(
        f['path'] not in ('awakening_stage', 'awakening_selection') for f in descriptors
    )


@pytest.mark.parametrize(
    'raw,expected',
    [
        ('1.5', '1.5'),
        ('1,5', '1.5'),
        ('2.560', '2.560'),
        ('.6', '0.6'),
        ('2560.', '2560'),
    ],
)
def test_decimal_input_keeps_decimal_not_thousands(catalog, raw, expected):
    draft = RecordDraft(new_record('MODULE', catalog), catalog)
    assert draft.set_value('main_stats.STAT_ATK.value', raw, numeric=True)
    assert draft.record['main_stats']['STAT_ATK']['value']['value'] == expected


@pytest.mark.parametrize('raw', ['-999', 'abc', '80ü8', '80 8', '😀'])
def test_invalid_input_is_local_retained_and_unknown_can_resolve(catalog, raw):
    draft = RecordDraft(new_record('MODULE', catalog), catalog)
    assert not draft.set_value('main_stats.STAT_ATK.value', raw, numeric=True)
    assert draft.raw_inputs['main_stats.STAT_ATK.value'] == raw
    with pytest.raises(InventoryError):
        draft.validated()
    draft.set_unknown('main_stats.STAT_ATK.value')
    checked, _ = draft.validated()
    assert checked['main_stats']['STAT_ATK']['value']['value'] is None
