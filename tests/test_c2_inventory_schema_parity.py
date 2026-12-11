"""Optimized validator must match the frozen Research schema examples."""

import json
from pathlib import Path
import pytest
from nte_gear_optimizer_app.inventory_schema import (
    load_contract,
    compiled_predicate,
    interpreted_validate,
    SchemaError,
)

F = Path(__file__).parent / 'fixtures/inventory_2c2'
CASES = json.loads(
    (F / 'inventory_examples/expectations.json').read_text(encoding='utf-8')
)


@pytest.mark.parametrize('case', CASES, ids=lambda c: c['file'])
def test_frozen_schema_expected_and_both_evaluators(case):
    root = load_contract()
    value = json.loads((F / case['file']).read_bytes())
    fast = compiled_predicate(root, root)(value)
    try:
        interpreted_validate(value, root, root)
        slow = True
    except SchemaError:
        slow = False
    assert fast == slow == case['schema_expected']


@pytest.mark.parametrize(
    'schema,good,bad',
    [
        ({'type': 'integer', 'minimum': 0, 'maximum': 6}, [0, 6], [True, -1, 7, 1.0]),
        ({'const': 0}, [0], [False, '0', None]),
        ({'enum': ['S', 'A', 'B']}, ['S'], ['s', None]),
        (
            {
                'type': 'array',
                'prefixItems': [{'const': 1}, {'const': 2}],
                'minItems': 2,
                'maxItems': 2,
            },
            [[1, 2]],
            [[2, 1], [1], [], [1, 2, 3]],
        ),
        (
            {
                'type': 'object',
                'required': ['a'],
                'additionalProperties': False,
                'properties': {'a': {'type': 'string'}},
            },
            [{'a': 'x'}],
            [{}, {'a': 2}, {'a': 'x', 'b': 1}],
        ),
    ],
)
def test_keyword_boundary_mutations(schema, good, bad):
    predicate = compiled_predicate(schema, schema)
    assert all(predicate(v) for v in good)
    assert not any(predicate(v) for v in bad)
