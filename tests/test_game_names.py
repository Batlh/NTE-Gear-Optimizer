from copy import deepcopy

from nte_gear_optimizer_app.game_names import (
    name_pair,
    available_languages,
    bundled_names,
)


def test_english_fallback_without_table_never_shows_id(monkeypatch):
    import nte_gear_optimizer_app.game_names as module

    monkeypatch.setattr(module, 'bundled_names', lambda: [])
    assert (
        name_pair('ARK', 'INTERNAL_ID', 'Existing English')['primary']
        == 'Existing English'
    )
    assert name_pair('ARK', 'INTERNAL_ID')['primary'] == 'Unbekannt'


def test_synthetic_names_are_display_only_and_searchable():
    rows = [
        {
            'ObjectKind': 'ARK',
            'ObjectID': 'SYNTHETIC_ARK',
            'Language': lang,
            'DisplayName': name,
        }
        for lang, name in [
            ('de', 'Künstlicher Testname'),
            ('en', 'Synthetic Test Name'),
        ]
    ]
    catalog = {'Names': rows}
    before = deepcopy(catalog)
    pair = name_pair('ARK', 'SYNTHETIC_ARK', catalog=catalog)
    assert pair['primary'] == 'Künstlicher Testname'
    assert pair['secondary'] == 'Synthetic Test Name'
    assert 'synthetic test' in pair['search']
    assert catalog == before
    assert (
        name_pair('ARK', 'SYNTHETIC_ARK', catalog=catalog, language='fr')['primary']
        == 'Synthetic Test Name'
    )


def test_languages_require_font_coverage():
    rows = [
        {'Language': 'en', 'DisplayName': 'Test'},
        {'Language': 'ja', 'DisplayName': '日本語'},
    ]
    assert available_languages(rows, lambda text: all(ord(c) < 128 for c in text)) == [
        'en'
    ]


def test_real_table_contains_only_sourced_english_names():
    rows = bundled_names()
    assert rows and {r['Language'] for r in rows} == {'en'}
    assert all(r['SourceID'] and r['EvidenceClass'] for r in rows)
    assert len({(r['ObjectKind'], r['ObjectID'], r['Language']) for r in rows}) == len(
        rows
    )


def test_actual_bundled_font_coverage():
    from nte_gear_optimizer_app.game_names import bundled_supports, bundled_codepoints

    assert len(bundled_codepoints()) > 1000
    assert bundled_supports('Änderung – Weiß ü ß Test')
    assert not bundled_supports('日本語')
    assert available_languages(bundled_names(), bundled_supports) == ['en']
