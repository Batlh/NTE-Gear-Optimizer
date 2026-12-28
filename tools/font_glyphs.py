"""Report missing display-name glyphs without changing names or blocking use."""

import unicodedata


def missing_catalog_glyphs(cmap, catalog):
    result = []
    for group, field in [
        ('Characters', 'CharacterName'),
        ('Arks', 'ArkName'),
        ('Profiles', 'Name'),
        ('Sets', 'SetName'),
    ]:
        for row in catalog.get(group, []):
            value = row.get(field) or ''
            missing = sorted(
                {
                    ord(char)
                    for char in value
                    if not char.isspace()
                    and not unicodedata.category(char).startswith('C')
                    and ord(char) not in cmap
                }
            )
            if missing:
                result.append(
                    {
                        'group': group,
                        'name': value,
                        'missing_codepoints': [f'U+{code:04X}' for code in missing],
                    }
                )
    return result
