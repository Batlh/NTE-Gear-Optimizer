"""Import the actual delivered synthetic mixed inventory through the real importer."""

from pathlib import Path
from collections import Counter
from nte_gear_optimizer_app import inventory_codec as I
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog


def test_samsung_mixed_2000_fixture_is_import_ready_with_synthetic_provenance():
    raw = (
        Path(__file__).parent
        / 'fixtures/inventory_2c2b/INVENTAR_TEST_2000_SYNTHETISCH.json'
    ).read_bytes()
    result = I.validate_file(raw, catalog=load_extended_catalog())
    assert not result['rejected'] and not result['deferred']
    assert Counter(r['record_type'] for r in result['records']) == {
        'MODULE': 667,
        'CARTRIDGE': 667,
        'ARK': 666,
    }
    assert len({r['id'] for r in result['records']}) == 2000
    assert all(
        src['kind'] == 'SYNTHETIC'
        for r in result['records']
        for src in r['sources'].values()
    )
