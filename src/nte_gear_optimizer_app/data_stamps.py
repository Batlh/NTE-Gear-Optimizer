"""Catalogue-authorized stamp equivalence; never rewrites saved provenance."""

import re


def current_stamp(catalog):
    return {
        'package_id': catalog.get('PackageID') or 'NTE_PATCH_' + catalog['Patch'],
        'package_sha256': catalog['PayloadSHA256'],
    }


def _valid(stamp):
    return (
        isinstance(stamp, dict)
        and set(stamp) == {'package_id', 'package_sha256'}
        and isinstance(stamp['package_id'], str)
        and bool(stamp['package_id'])
        and isinstance(stamp['package_sha256'], str)
        and re.fullmatch('[0-9A-Fa-f]{64}', stamp['package_sha256']) is not None
    )


def is_current_stamp(catalog, stamp):
    if not _valid(stamp):
        return False
    return stamp == current_stamp(catalog) or any(
        _valid(old) and stamp == old for old in catalog.get('EquivalentDataStamps', [])
    )
