"""Data-only game names. Saved records continue to contain identifiers only."""

import csv
from functools import cache
from importlib.resources import files
import io


_language = 'de'


def selected_language():
    return _language


def select_language(language):
    global _language
    if language not in available_languages(bundled_names(), bundled_supports):
        raise ValueError(
            'Für diese Sprache sind keine vollständig darstellbaren Namen vorhanden.'
        )
    _language = language


@cache
def bundled_names():
    import json

    root = files('nte_gear_optimizer_app').joinpath('assets')
    try:
        text = root.joinpath('names.tsv').read_text(encoding='utf-8')
        rows = list(csv.DictReader(io.StringIO(text), delimiter='\t'))
    except OSError, UnicodeError:
        rows = []
    try:
        catalog_rows = json.loads(
            root.joinpath('catalog.json').read_text(encoding='utf-8')
        ).get('Names', [])
    except OSError, UnicodeError, ValueError:
        catalog_rows = []
    overrides = {
        (r.get('ObjectKind'), r.get('ObjectID'), r.get('Language'))
        for r in catalog_rows
    }
    return [
        r
        for r in rows
        if (r.get('ObjectKind'), r.get('ObjectID'), r.get('Language')) not in overrides
    ] + catalog_rows


def name_pair(kind, identifier, english=None, *, catalog=None, language=None):
    language = selected_language() if language is None else language
    rows = (catalog or {}).get('Names', []) or bundled_names()
    choices = {}
    ambiguous = set()
    for row in rows:
        if row.get('ObjectKind') == kind and row.get('ObjectID') == identifier:
            lang, name = row.get('Language'), row.get('DisplayName')
            if not isinstance(name, str) or not name.strip():
                continue
            if lang in choices and choices[lang] != name:
                ambiguous.add(lang)
            choices[lang] = name
    choices = {k: v for k, v in choices.items() if k not in ambiguous}
    english = choices.get('en') or english or 'Unbekannt'
    primary = choices.get(language) or english
    return {
        'primary': primary,
        'secondary': english if primary != english else '',
        'search': (primary + ' ' + english).casefold(),
    }


def available_languages(rows, supports):
    languages = {r.get('Language') for r in rows}
    return sorted(
        lang
        for lang in languages
        if isinstance(lang, str)
        and all(
            supports(r['DisplayName'])
            for r in rows
            if r.get('Language') == lang and isinstance(r.get('DisplayName'), str)
        )
    )


@cache
def bundled_codepoints():
    """Read Unicode cmap coverage of the two existing bundled TrueType fonts."""
    import struct

    def coverage(raw):
        def u16(offset):
            return struct.unpack_from('>H', raw, offset)[0]

        def u32(offset):
            return struct.unpack_from('>I', raw, offset)[0]

        table = None
        for i in range(u16(4)):
            record = 12 + 16 * i
            if raw[record : record + 4] == b'cmap':
                table = u32(record + 8)
                break
        if table is None:
            return set()
        found = set()
        for i in range(u16(table + 2)):
            record = table + 4 + 8 * i
            platform, encoding = u16(record), u16(record + 2)
            if platform != 0 and not (platform == 3 and encoding in (1, 10)):
                continue
            offset = table + u32(record + 4)
            fmt = u16(offset)
            if fmt == 12:
                for j in range(u32(offset + 12)):
                    group = offset + 16 + 12 * j
                    start, end, glyph = u32(group), u32(group + 4), u32(group + 8)
                    found.update(range(start + (glyph == 0), min(end, 0x10FFFF) + 1))
            elif fmt == 4:
                count = u16(offset + 6) // 2
                ends = offset + 14
                starts = ends + 2 * count + 2
                deltas = starts + 2 * count
                ranges = deltas + 2 * count
                for j in range(count):
                    for cp in range(u16(starts + 2 * j), u16(ends + 2 * j) + 1):
                        if cp == 0xFFFF:
                            continue
                        distance = u16(ranges + 2 * j)
                        glyph = (cp + u16(deltas + 2 * j)) & 0xFFFF
                        if distance:
                            glyph = u16(
                                ranges
                                + 2 * j
                                + distance
                                + 2 * (cp - u16(starts + 2 * j))
                            )
                            if glyph:
                                glyph = (glyph + u16(deltas + 2 * j)) & 0xFFFF
                        if glyph:
                            found.add(cp)
        return found

    root = files('nte_gear_optimizer_app').joinpath('assets')
    try:
        return frozenset(
            coverage(root.joinpath('DejaVuSans.ttf').read_bytes())
            & coverage(root.joinpath('DejaVuSans-Bold.ttf').read_bytes())
        )
    except OSError, ValueError, struct.error:
        import json

        try:
            data = json.loads(
                root.joinpath('font_coverage.json').read_text(encoding='utf-8')
            )
            if (
                data.get('format') != 'NTE_BUNDLED_FONT_COVERAGE'
                or data.get('version') != 1
            ):
                return frozenset()
            ranges = data['ranges']
            if any(
                not isinstance(pair, list)
                or len(pair) != 2
                or any(type(v) is not int for v in pair)
                or not 0 <= pair[0] <= pair[1] <= 0x10FFFF
                for pair in ranges
            ):
                return frozenset()
            return frozenset(
                cp for start, end in ranges for cp in range(start, end + 1)
            )
        except OSError, ValueError, KeyError, TypeError:
            return frozenset()


def bundled_supports(text):
    return all(c.isspace() or ord(c) in bundled_codepoints() for c in text)


def display_name(kind, identifier, english=None, *, catalog=None):
    pair = name_pair(kind, identifier, english, catalog=catalog)
    return pair['primary'] + ('\n' + pair['secondary'] if pair['secondary'] else '')


def hierarchy_markup(text, secondary_px):
    """Escaped native presentation only; raw names remain the search/ID data."""

    def escape(value):
        return value.replace('&', '&amp;').replace('[', '&bl;').replace(']', '&br;')

    primary, separator, secondary = text.partition('\n')
    if not separator:
        return escape(primary)
    return (
        '[b]'
        + escape(primary)
        + '[/b]\n[size='
        + str(max(1, round(secondary_px)))
        + ']'
        + escape(secondary)
        + '[/size]'
    )


def name_signature(catalog):
    """Only visible-name dependencies; no calculation or saved state."""
    return selected_language(), tuple(
        (
            row.get('ObjectKind'),
            row.get('ObjectID'),
            row.get('Language'),
            row.get('DisplayName'),
        )
        for row in catalog.get('Names', [])
    )
