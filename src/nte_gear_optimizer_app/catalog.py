"""Only bundled, hash-bound reference data. No user-file import interface."""

import json
from importlib.resources import files


def load_catalog(root=None):
    root = files('nte_gear_optimizer_app').joinpath('assets') if root is None else root
    return json.loads(root.joinpath('catalog.json').read_text(encoding='utf-8'))


def branch_profile(row):
    return {**row, 'CycleType': row.get('CycleReactionType')}
