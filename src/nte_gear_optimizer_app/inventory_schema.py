"""Dependency-free evaluator for the bundled, hash-bound inventory schema.

This is deliberately not a public JSON Schema engine. The supported keyword
set is checked before use, so a future Research schema cannot silently weaken
validation. No caller-supplied schemas or network references are evaluated.
"""

from datetime import datetime
from importlib.resources import files
import json
import re


class SchemaError(ValueError):
    pass


ANNOTATIONS = {'$schema', '$id', 'title', 'description', '$defs', 'default', 'examples'}
KEYWORDS = {
    '$ref',
    'type',
    'properties',
    'required',
    'additionalProperties',
    'minLength',
    'maxLength',
    'pattern',
    'enum',
    'const',
    'anyOf',
    'allOf',
    'oneOf',
    'if',
    'then',
    'else',
    'format',
    'minItems',
    'maxItems',
    'uniqueItems',
    'prefixItems',
    'items',
    'minimum',
    'maximum',
    'minProperties',
}


def load_contract():
    root = json.loads(
        files('nte_gear_optimizer_app')
        .joinpath('assets/inventory/inventory_schema.json')
        .read_text(encoding='utf-8')
    )

    def check(node):
        if not isinstance(node, dict):
            return
        for key, value in node.items():
            if key not in KEYWORDS | ANNOTATIONS and not key.startswith('x-'):
                raise SchemaError('Nicht unterstütztes Schema-Schlüsselwort: ' + key)
            if key in ('properties', '$defs'):
                for child in value.values():
                    check(child)
            elif key in ('allOf', 'anyOf', 'oneOf', 'prefixItems'):
                for child in value:
                    check(child)
            elif key in ('if', 'then', 'else', 'items', 'additionalProperties'):
                check(value)

    check(root)
    return root


def interpreted_validate(value, schema, root, path='$'):
    def fail(reason):
        raise SchemaError(path + ': ' + reason)

    if schema is True:
        return
    if schema is False:
        fail('nicht erlaubt')
    if '$ref' in schema:
        ref = schema['$ref']
        if not ref.startswith('#/'):
            fail('externe Referenz nicht erlaubt')
        target = root
        for key in ref[2:].split('/'):
            target = target[key.replace('~1', '/').replace('~0', '~')]
        interpreted_validate(value, target, root, path)
    expected = schema.get('type')
    predicates = {
        'object': lambda v: isinstance(v, dict),
        'array': lambda v: isinstance(v, list),
        'string': lambda v: isinstance(v, str),
        'integer': lambda v: type(v) is int,
        'number': lambda v: type(v) is int,
        'boolean': lambda v: type(v) is bool,
        'null': lambda v: v is None,
    }
    if expected is not None:
        types = expected if isinstance(expected, list) else [expected]
        if not any(predicates[t](value) for t in types):
            fail('Typ ' + str(expected) + ' erforderlich')
    if 'const' in schema and (
        type(value) is not type(schema['const']) or value != schema['const']
    ):
        fail('Konstante ungleich')
    if 'enum' in schema and not any(
        type(value) is type(v) and value == v for v in schema['enum']
    ):
        fail('Wert nicht in erlaubter Auswahl')
    for mode in ('allOf', 'anyOf', 'oneOf'):
        if mode not in schema:
            continue
        count = 0
        for child in schema[mode]:
            try:
                interpreted_validate(value, child, root, path)
                count += 1
            except SchemaError:
                pass
        wanted = len(schema[mode]) if mode == 'allOf' else 1
        if (mode == 'anyOf' and count == 0) or (mode != 'anyOf' and count != wanted):
            fail(mode + ' nicht erfüllt')
    if 'if' in schema:
        try:
            interpreted_validate(value, schema['if'], root, path)
            branch = 'then'
        except SchemaError:
            branch = 'else'
        if branch in schema:
            interpreted_validate(value, schema[branch], root, path)
    if isinstance(value, dict):
        for key in schema.get('required', []):
            if key not in value:
                fail('Pflichtfeld fehlt: ' + key)
        if len(value) < schema.get('minProperties', 0):
            fail('zu wenige Felder')
        properties = schema.get('properties', {})
        for key, child in value.items():
            if key in properties:
                interpreted_validate(child, properties[key], root, path + '.' + key)
            elif 'additionalProperties' in schema:
                interpreted_validate(
                    child, schema['additionalProperties'], root, path + '.' + key
                )
    if isinstance(value, list):
        if len(value) < schema.get('minItems', 0) or len(value) > schema.get(
            'maxItems', len(value)
        ):
            fail('Anzahl unzulässig')
        if schema.get('uniqueItems'):
            keys = [json.dumps(v, sort_keys=True, ensure_ascii=False) for v in value]
            if len(set(keys)) != len(keys):
                fail('doppelte Einträge')
        prefix = schema.get('prefixItems', [])
        for i, child in enumerate(value):
            item_schema = prefix[i] if i < len(prefix) else schema.get('items', True)
            interpreted_validate(child, item_schema, root, path + '[' + str(i) + ']')
    if isinstance(value, str):
        if len(value) < schema.get('minLength', 0) or len(value) > schema.get(
            'maxLength', len(value)
        ):
            fail('Textlänge unzulässig')
        if 'pattern' in schema and re.search(schema['pattern'], value) is None:
            fail('Textformat unzulässig')
        if schema.get('format') == 'date-time':
            try:
                date = datetime.fromisoformat(value)
                if date.utcoffset() is None:
                    raise ValueError()
            except ValueError:
                fail('Datum ungültig')
    if type(value) is int:
        if value < schema.get('minimum', value) or value > schema.get('maximum', value):
            fail('Zahl außerhalb des Bereichs')


# Compile the frozen schema once to predicates. The interpreted evaluator is
# retained for precise errors and independent parity tests. This changes no
# schema, gameplay rule, transport bytes, or failure scope.
_PREDICATES = {}
_TYPES = {
    'object': lambda v: isinstance(v, dict),
    'array': lambda v: isinstance(v, list),
    'string': lambda v: isinstance(v, str),
    'integer': lambda v: type(v) is int,
    'number': lambda v: type(v) is int,
    'boolean': lambda v: type(v) is bool,
    'null': lambda v: v is None,
}


def compiled_predicate(schema, root):
    key = (id(schema), id(root))
    if key in _PREDICATES:
        return _PREDICATES[key][2]
    if schema is True:
        return lambda value: True
    if schema is False:
        return lambda value: False
    checks = []
    if '$ref' in schema:
        if not schema['$ref'].startswith('#/'):
            raise SchemaError('Externe Schema-Referenz nicht erlaubt')
        target = root
        for token in schema['$ref'][2:].split('/'):
            target = target[token.replace('~1', '/').replace('~0', '~')]
        checks.append(compiled_predicate(target, root))
    if 'type' in schema:
        kinds = schema['type'] if isinstance(schema['type'], list) else [schema['type']]
        predicates = tuple(_TYPES[k] for k in kinds)
        checks.append(lambda v, p=predicates: any(f(v) for f in p))
    if 'const' in schema:
        const = schema['const']
        checks.append(lambda v, c=const: type(v) is type(c) and v == c)
    if 'enum' in schema:
        values = tuple(schema['enum'])
        checks.append(
            lambda v, values=values: any(type(v) is type(c) and v == c for c in values)
        )
    for mode in ('allOf', 'anyOf', 'oneOf'):
        if mode not in schema:
            continue
        children = tuple(compiled_predicate(c, root) for c in schema[mode])
        if mode == 'allOf':
            checks.append(lambda v, c=children: all(f(v) for f in c))
        elif mode == 'anyOf':
            checks.append(lambda v, c=children: any(f(v) for f in c))
        else:
            checks.append(lambda v, c=children: sum(f(v) for f in c) == 1)
    if 'if' in schema:
        condition = compiled_predicate(schema['if'], root)
        yes = compiled_predicate(schema.get('then', True), root)
        no = compiled_predicate(schema.get('else', True), root)
        checks.append(lambda v, c=condition, y=yes, n=no: y(v) if c(v) else n(v))
    if any(
        k in schema
        for k in ('properties', 'required', 'additionalProperties', 'minProperties')
    ):
        required = frozenset(schema.get('required', ()))
        properties = {
            k: compiled_predicate(v, root)
            for k, v in schema.get('properties', {}).items()
        }
        additional = schema.get('additionalProperties', True)
        extra = compiled_predicate(additional, root)
        minimum = schema.get('minProperties', 0)

        def object_check(
            v,
            required=required,
            properties=properties,
            additional=additional,
            extra=extra,
            minimum=minimum,
        ):
            if not isinstance(v, dict):
                return True
            if len(v) < minimum or not required <= v.keys():
                return False
            if not all(check(v[k]) for k, check in properties.items() if k in v):
                return False
            return additional is True or all(
                extra(child) for k, child in v.items() if k not in properties
            )

        checks.append(object_check)
    if any(
        k in schema
        for k in ('prefixItems', 'items', 'minItems', 'maxItems', 'uniqueItems')
    ):
        prefix = tuple(
            compiled_predicate(c, root) for c in schema.get('prefixItems', ())
        )
        rest = compiled_predicate(schema.get('items', True), root)
        low, high = schema.get('minItems', 0), schema.get('maxItems')
        unique = schema.get('uniqueItems', False)

        def array_check(v, prefix=prefix, rest=rest, low=low, high=high, unique=unique):
            if not isinstance(v, list):
                return True
            if len(v) < low or high is not None and len(v) > high:
                return False
            if unique:
                keys = [json.dumps(x, sort_keys=True, ensure_ascii=False) for x in v]
                if len(set(keys)) != len(keys):
                    return False
            return all(
                (prefix[i] if i < len(prefix) else rest)(child)
                for i, child in enumerate(v)
            )

        checks.append(array_check)
    if any(k in schema for k in ('pattern', 'minLength', 'maxLength', 'format')):
        pattern = re.compile(schema['pattern']) if 'pattern' in schema else None
        low, high = schema.get('minLength', 0), schema.get('maxLength')
        date_time = schema.get('format') == 'date-time'

        def string_check(v, pattern=pattern, low=low, high=high, date_time=date_time):
            if not isinstance(v, str):
                return True
            if len(v) < low or high is not None and len(v) > high:
                return False
            if pattern is not None and pattern.search(v) is None:
                return False
            if date_time:
                try:
                    return datetime.fromisoformat(v).utcoffset() is not None
                except ValueError:
                    return False
            return True

        checks.append(string_check)
    if 'minimum' in schema or 'maximum' in schema:
        minimum, maximum = schema.get('minimum'), schema.get('maximum')
        checks.append(
            lambda v, lo=minimum, hi=maximum: (
                type(v) is not int
                or (lo is None or v >= lo)
                and (hi is None or v <= hi)
            )
        )
    frozen = tuple(checks)

    def predicate(v):
        return all(check(v) for check in frozen)

    _PREDICATES[key] = (schema, root, predicate)
    return predicate


def validate(value, schema, root, path='$'):
    if not compiled_predicate(schema, root)(value):
        interpreted_validate(value, schema, root, path)
        # If evaluators ever disagree, fail rather than accept unchecked data.
        raise SchemaError(path + ': Validatoren widersprechen sich')
