"""Canonical inventory bytes without an extra integer-digit game limit.

No global interpreter limits are changed. Chunk conversion is bounded by the
existing 8192-byte record / 4096-byte header / 16MiB file contracts.
"""

from copy import deepcopy
import hashlib, json, re
from .comparison_storage import NonCanonicalNumber


def integer_text(value):
    if value.bit_length() <= 1024:
        return str(value)
    negative = value < 0
    value = abs(value)
    parts = []
    while value:
        value, part = divmod(value, 10**500)
        parts.append(part)
    text = str(parts.pop()) + ''.join(str(v).zfill(500) for v in reversed(parts))
    return ('-' if negative else '') + text


def integer_token(token):
    if len(token) > 8192:
        return NonCanonicalNumber(token)
    negative = token.startswith('-')
    digits = token[1:] if negative else token
    value = 0
    for i in range(0, len(digits), 500):
        chunk = digits[i : i + 500]
        value = value * 10 ** len(chunk) + int(chunk)
    return -value if negative else value


def _slow_canonical(value):
    if value is None:
        return b'null'
    if type(value) is bool:
        return b'true' if value else b'false'
    if type(value) is int:
        return integer_text(value).encode('ascii')
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False, allow_nan=False).encode('utf-8')
    if isinstance(value, list):
        return b'[' + b','.join(_slow_canonical(v) for v in value) + b']'
    if isinstance(value, dict):
        if any(not isinstance(k, str) for k in value):
            raise ValueError('JSON keys must be strings')
        return (
            b'{'
            + b','.join(
                _slow_canonical(k) + b':' + _slow_canonical(value[k])
                for k in sorted(value)
            )
            + b'}'
        )
    raise ValueError('Only canonical JSON integers, strings, booleans and null')


def canonical(value):
    def needs_slow(node):
        # Same complete type/key checks, without a Python call and generator
        # at every JSON node. Large integers still use the bounded slow writer.
        pending = [node]
        while pending:
            child = pending.pop()
            if type(child) is int:
                if child.bit_length() > 1024:
                    return True
            elif child is None or type(child) is bool or isinstance(child, str):
                continue
            elif isinstance(child, list):
                pending.extend(child)
            elif isinstance(child, dict):
                if any(not isinstance(key, str) for key in child):
                    raise ValueError('JSON keys must be strings')
                pending.extend(child.values())
            else:
                raise ValueError(
                    'Only canonical JSON integers, strings, booleans and null'
                )
        return False

    if needs_slow(value):
        return _slow_canonical(value)
    return json.dumps(
        value,
        sort_keys=True,
        separators=(',', ':'),
        ensure_ascii=False,
        allow_nan=False,
    ).encode('utf-8')


def checksum(record):
    return hashlib.sha256(
        canonical({k: v for k, v in record.items() if k != 'checksum'})
    ).hexdigest()


def seal(record):
    result = deepcopy(record)
    result['checksum'] = checksum(result)
    return result


def display_integer(value):
    text = integer_text(value)
    return text if len(text) <= 24 else text[:12] + '… (' + str(len(text)) + ' Ziffern)'


def display_number(value):
    """Display only; IDs, canonical values and input parsing stay unchanged."""
    text = display_integer(value) if type(value) is int else str(value)
    if re.fullmatch(r'-?[0-9]+(?:\.[0-9]+)?', text):
        return text.replace('.', ',')
    return text
