from copy import deepcopy

from nte_gear_optimizer_app.data_stamps import is_current_stamp


def test_equivalent_stamp_never_rewrites_provenance():
    stamp = {'package_id': 'OLD', 'package_sha256': 'A' * 64}
    catalog = {
        'Patch': 'TEST',
        'PackageID': 'NEW',
        'PayloadSHA256': 'B' * 64,
        'EquivalentDataStamps': [deepcopy(stamp)],
    }
    before = deepcopy(stamp)
    assert is_current_stamp(catalog, stamp)
    assert stamp == before
    assert is_current_stamp(catalog, {'package_id': 'NEW', 'package_sha256': 'B' * 64})
    assert not is_current_stamp(
        catalog, {'package_id': 'OTHER', 'package_sha256': 'A' * 64}
    )
    assert not is_current_stamp(
        catalog, {'package_id': 'OLD', 'package_sha256': 'C' * 64}
    )
    assert not is_current_stamp(catalog, None)
    assert not is_current_stamp(catalog, {})
