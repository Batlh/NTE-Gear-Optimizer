"""Guide column fit from measured words, never a font-scaled width cutoff."""

import re


def minimum_word_width(text, measure):
    words = [part for part in re.split(r'[ \t\n\r\f\v]+|(?<=-)', str(text)) if part]
    return max((measure(word) for word in words), default=0)


def guide_columns(model, width, measure, gap=8):
    count = len(model['columns'])
    first = (
        max(
            [measure('Wert')]
            + [minimum_word_width(row['label'], measure) for row in model['rows']]
        )
        + 8
    )
    values = []
    for i, column in enumerate(model['columns']):
        needed = [minimum_word_width(column['label'], measure)]
        needed += [
            minimum_word_width(row['cells'][i]['value'], measure)
            for row in model['rows']
        ]
        values.append(max(needed, default=0) + 8)
    stacked = count > 1 and (
        first + max(values, default=0) * count + gap * count > width
    )
    if stacked:
        return True, None
    remaining = max(0, width - gap * count)
    first_width = min(
        max(first, remaining * 0.35),
        max(first, remaining - max(values, default=0) * count),
    )
    value_width = (remaining - first_width) / count if count else 0
    return False, [first_width] + [value_width] * count


def safe_stat_label(text, width, measure):
    if measure(text) <= width:
        return text
    return text.replace('-', '-\n')
