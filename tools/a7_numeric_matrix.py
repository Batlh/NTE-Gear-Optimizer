"""Phase2A7 user-contract fixtures, independent from parser implementation."""

import csv
from pathlib import Path

CASES = list(
    csv.DictReader(
        (
            Path(__file__).resolve().parents[1] / 'tests/fixtures/phase2a7_numbers.tsv'
        ).open(encoding='utf-8'),
        delimiter='\t',
    )
)
