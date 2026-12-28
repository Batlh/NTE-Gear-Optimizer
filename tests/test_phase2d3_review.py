"""Additional review/source/700-record regressions for 2D-3; no UI."""

from copy import deepcopy
import json
from pathlib import Path
import uuid
import pytest
from nte_gear_optimizer_app import ark_types
from nte_gear_optimizer_app.inventory_canonical import seal
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
from nte_gear_optimizer_app.presentation_messages import human_message
from nte_gear_optimizer_app.guide_display import guide_lines

ROOT = Path(__file__).parents[1]


@pytest.mark.parametrize(
    'message',
    [
        'INV-R07: Unbekannte Master-ID: NITSA',
        'Unbekannte ID: profile_id',
        'Unknown character NITSA',
    ],
)
def test_unknown_identifier_exact_review_notice(message):
    assert (
        human_message(message)
        == 'In dieser App-Version unbekannt. Bitte App aktualisieren.'
    )


def test_700_stamp_adoption_preserves_each_value_and_archived_state(tmp_path):
    old = json.loads((ROOT / 'data/patch_1_6_r1/base_catalog_2d2.json').read_bytes())
    original = json.loads(
        (
            ROOT / 'tests/fixtures/inventory_2c2/inventory_examples/01_module.json'
        ).read_bytes()
    )['records'][0]
    records = []
    for i in range(700):
        value = deepcopy(original)
        value['id'] = str(uuid.UUID(int=i + 1, version=4))
        records.append(seal(value))
    archived = {r['id'] for r in records[::2]}
    before = InventoryStore(tmp_path, old, 'synthetic')
    before.commit(records=records, archived=archived)
    current = InventoryStore(tmp_path, load_extended_catalog(), 'synthetic').load()
    assert current.different_stamp_count() == 700
    with pytest.raises(Exception):
        current.adopt_all_data_stamps(confirmed=False)
    assert current.records == records
    assert current.adopt_all_data_stamps(confirmed=True) == 700
    assert current.archived == archived and current.different_stamp_count() == 0
    for old_row, new_row in zip(records, current.records, strict=True):
        assert {k for k in old_row if old_row[k] != new_row[k]} <= {
            'data_stamp',
            'updated_utc',
            'checksum',
        }
        assert current.checksum_matches(old_row['checksum'], new_row)
    reopened = InventoryStore(tmp_path, load_extended_catalog(), 'synthetic').load()
    assert reopened.records == current.records and reopened.archived == archived
    assert all(
        reopened.checksum_matches(old['checksum'], new)
        for old, new in zip(records, reopened.records, strict=True)
    )


def test_type_filter_corruption_disables_only_optional_filter(monkeypatch):
    class Broken:
        def joinpath(self, *parts):
            return self

        def read_text(self, **kwargs):
            return '{"Rows":[{"ArkType":"FAKE"}],"Aliases":[]}'

    monkeypatch.setattr(ark_types, 'files', lambda *args: Broken())
    ark_types.type_aliases.cache_clear()
    try:
        assert ark_types.load_character_ark_types() == []
        assert ark_types.character_type('NITSA', []) is None
    finally:
        ark_types.type_aliases.cache_clear()


def test_all_guide_values_have_human_labels_source_date_and_profile():
    catalog = load_extended_catalog()
    rows = catalog['GuideTargets']
    assert len({r['StatID'] for r in rows}) == 15
    for profile in catalog['Profiles']:
        selected = [r for r in rows if r['BuildProfileID'] == profile['BuildProfileID']]
        lines = guide_lines(selected, catalog)
        if not selected:
            assert lines == []
            continue
        text = '\n'.join(lines)
        assert 'STAT_' not in text and 'BUILD_' not in text
        from nte_gear_optimizer_app.guide_display import branch_notice

        notice = branch_notice(profile['CharacterID'], catalog)
        # Ergänzung 1 explicitly moves this notice out of guide values.
        assert len(lines) == len(selected) + 2
        assert all('25.12.2026' in line for line in lines[2:])
        assert not any('Leistungszweigen' in line for line in lines)
        from nte_gear_optimizer_app.viewmodel import ComparisonViewModel

        vm = ComparisonViewModel(catalog)
        vm.choose_character(profile['CharacterID'])
        vm.choose_profile(profile['BuildProfileID'])
        if notice:
            assert notice in vm.display().split('Hinweise', 1)[1]


def test_all_inventory_stats_have_nontechnical_names():
    from nte_gear_optimizer_app.inventory_codec import evidence
    from nte_gear_optimizer_app.inventory_fields import display_choice

    e = evidence()
    ids = set(e['stat_units']) | {
        r['CanonicalID'] for r in e['registry'] if r['IDType'] == 'STAT'
    }
    for stat in ids:
        assert not display_choice('stat_id', stat, {}).startswith('STAT_')
