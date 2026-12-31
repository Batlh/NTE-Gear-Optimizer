"""CI-only missing-value fixture; excluded from the delivered production package."""

from copy import deepcopy

_original = None


def apply(adapter, name):
    global _original
    if name == 'missing_secondary':
        if _original is None:
            _original = adapter.vm.catalog
        catalog = deepcopy(_original)
        next(row for row in catalog['Arks'] if row['ArkID'] == 'ARK_E8_Q')[
            'SecondaryValue'
        ] = None
        adapter.vm.catalog = catalog
    elif name == 'restore':
        if _original is not None:
            adapter.vm.catalog = _original
        _original = None
    else:
        raise ValueError('Unsupported CI display fixture')
