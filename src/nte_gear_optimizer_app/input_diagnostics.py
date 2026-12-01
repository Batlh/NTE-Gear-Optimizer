"""Journal presentation uses the exact same domain-aware hint as the UI."""

from .viewmodel import ark_level_hint, numeric_hint, normalize_field
from nte_gear_optimizer.numbers import ValueUnavailable


def field_record(key, value, *, editing=False):
    group, field = key
    hint = (
        ark_level_hint(value)
        if group == 'level'
        else numeric_hint(value, editing=editing, group=group, field=field)
    )
    try:
        normalized = (
            (str(int(value.strip())) if value.strip() and not hint else None)
            if group == 'level'
            else normalize_field(group, field, value)
        )
    except ValueUnavailable, ValueError, TypeError:
        normalized = None
    return {
        'group': group,
        'field': field,
        'raw': value,
        'normalized': normalized,
        'hint': hint,
        'accepted': not hint or normalized is not None,
    }
