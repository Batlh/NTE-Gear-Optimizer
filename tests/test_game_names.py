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
    from pathlib import Path
    import csv

    source = Path(__file__).parents[1] / 'data/patch_1_6B_r1/source/names.tsv'
    expected = list(
        csv.DictReader(source.read_text(encoding='utf-8').splitlines(), delimiter='\t')
    )

    def key(r):
        return (r['ObjectKind'], r['ObjectID'], r['Language'])

    expected = [{k: (None if v == '' else v) for k, v in r.items()} for r in expected]
    assert sorted(rows, key=key) == sorted(expected, key=key)
    assert {r['Language'] for r in rows} == {'de', 'en'}
    assert all(r['SourceID'] and r['EvidenceClass'] for r in rows)
    assert len({(r['ObjectKind'], r['ObjectID'], r['Language']) for r in rows}) == len(
        rows
    )


def test_actual_bundled_font_coverage():
    from nte_gear_optimizer_app.game_names import bundled_supports, bundled_codepoints

    assert len(bundled_codepoints()) > 1000
    assert bundled_supports('Änderung – Weiß ü ß Test')
    assert not bundled_supports('日本語')
    assert all(bundled_supports(r['DisplayName']) for r in bundled_names())
    assert available_languages(bundled_names(), bundled_supports) == sorted(
        {r['Language'] for r in bundled_names()}
    )


def test_bound_coverage_file_matches_actual_font_intersection():
    import json
    from importlib.resources import files
    from nte_gear_optimizer_app.game_names import bundled_codepoints

    root = files('nte_gear_optimizer_app').joinpath('assets')
    data = json.loads(root.joinpath('font_coverage.json').read_text(encoding='utf-8'))
    actual = bundled_codepoints()
    assert (
        frozenset(cp for lo, hi in data['ranges'] for cp in range(lo, hi + 1)) == actual
    )
    import hashlib

    for name, digest in data['font_sha256'].items():
        assert (
            hashlib.sha256(root.joinpath(name).read_bytes()).hexdigest().upper()
            == digest
        )


def test_native_name_hierarchy_escapes_all_source_markup():
    from nte_gear_optimizer_app.game_names import hierarchy_markup

    assert (
        hierarchy_markup('Synthetic [b] & name\nEnglish [url=x]', 12)
        == '[b]Synthetic &bl;b&br; &amp; name[/b]\n[size=12]English &bl;url=x&br;[/size]'
    )
    assert hierarchy_markup('<Test> & #', 12) == '<Test> &amp; #'


def test_real_page_signature_refreshes_names_without_changing_inputs(monkeypatch):
    import ast
    from pathlib import Path
    from types import SimpleNamespace
    import nte_gear_optimizer_app.game_names as names

    source = Path(__file__).parents[1] / 'src/nte_gear_optimizer_app/app.py'
    cls = next(
        n
        for n in ast.parse(source.read_text(encoding='utf-8')).body
        if isinstance(n, ast.ClassDef) and n.name == 'ComparisonApp'
    )
    node = next(
        n
        for n in cls.body
        if isinstance(n, ast.FunctionDef) and n.name == 'page_signature'
    )
    scope = {'name_signature': names.name_signature}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), 'exec'), scope)
    vm = SimpleNamespace(
        step=0,
        character_id='AKANE',
        ark_id=None,
        profile_id=None,
        branch_id=None,
        overrides={},
        catalog={'Names': []},
        last_result={'unchanged': 'result'},
    )
    owner = SimpleNamespace(
        vm=vm,
        details_expanded=False,
        clarification_expanded=False,
        show_all_values=False,
    )
    monkeypatch.setattr(names, '_language', 'de')
    first = scope['page_signature'](owner)
    vm.catalog['Names'] = [
        {
            'ObjectKind': 'CHARACTER',
            'ObjectID': 'AKANE',
            'Language': 'de',
            'DisplayName': 'Synthetic German fixture',
        }
    ]
    second = scope['page_signature'](owner)
    assert first != second
    monkeypatch.setattr(names, '_language', 'en')
    assert second != scope['page_signature'](owner)
    vm.step = 3
    english = scope['page_signature'](owner)
    monkeypatch.setattr(names, '_language', 'de')
    assert english != scope['page_signature'](owner)
    assert vm.overrides == {} and vm.last_result == {'unchanged': 'result'}


def test_kivy_markup_size_is_integer_at_fractional_system_font_scales():
    import re
    from nte_gear_optimizer_app.game_names import hierarchy_markup

    for scale, expected in [(1, 12), (1.1, 13), (1.15, 14), (1.3, 16)]:
        markup = hierarchy_markup('Synthetic primary\nEnglish secondary', 12 * scale)
        assert re.search(r'\[size=(\d+)\]', markup)[1] == str(expected)
