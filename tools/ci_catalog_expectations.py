"""Independent expected IDs for current CI probes, from hash-bound source data."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog

EXPECTED_ARK_IDS = frozenset(row['ArkID'] for row in load_extended_catalog()['Arks'])


def assert_complete_ark_choices(rows):
    actual = [row['id'] for row in rows if row['id'] is not None]
    assert len(rows) == len(EXPECTED_ARK_IDS) + 1
    assert len(actual) == len(set(actual))
    assert set(actual) == EXPECTED_ARK_IDS
    assert sum(row['id'] is None for row in rows) == 1
