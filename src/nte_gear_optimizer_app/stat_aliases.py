"""Approved Research stat_aliases.tsv (Patch1.6); interpretation only.

Existing serialized facts and their checksums are never migrated here.
"""

STAT_ALIASES = {
    'STAT_CYCLE': 'STAT_CYCLE_INTENSITY',
    'STAT_BREAK': 'STAT_BREAK_INTENSITY',
}


def canonical_stat(value):
    return STAT_ALIASES.get(value, value)


def unique_stat_choices(values):
    """One choice per meaning; retain an allowed storage ID for this field."""
    values = set(values)
    groups = {}
    for value in sorted(values):
        canonical = canonical_stat(value)
        groups[canonical] = canonical if canonical in values else value
    return sorted(groups.values())
