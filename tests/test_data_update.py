"""Offline compiler: real approved snapshot and explicitly synthetic additions."""

from copy import deepcopy
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location(
    'game_data_update', ROOT / 'tools/update_game_data.py'
)
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)
BASE = ROOT / 'tests/fixtures/data_update_base_assets'
SOURCE = ROOT / 'data/patch_1_6_r1/source'
APPROVAL = ROOT / 'data/game_updates/approval.json'


def write_rows(path, data):
    with path.open('w', encoding='utf-8', newline='\n') as stream:
        writer = csv.DictWriter(
            stream, fieldnames=list(data[0]), delimiter='\t', lineterminator='\n'
        )
        writer.writeheader()
        writer.writerows(data)


def manifest(source):
    data = [
        {'Name': p.name, 'Bytes': p.stat().st_size, 'SHA256': M.digest(p.read_bytes())}
        for p in sorted(source.iterdir())
        if p.is_file() and p.name != 'MANIFEST.tsv'
    ]
    write_rows(source / 'MANIFEST.tsv', data)
    return {
        'manifest_sha256': M.digest((source / 'MANIFEST.tsv').read_bytes()),
        'dateien': len(data),
    }


def table(name):
    return M.rows((SOURCE / (name + '.tsv')).read_bytes())


@pytest.fixture(scope='module')
def current():
    approval = json.loads(APPROVAL.read_bytes())
    questions, result = M.compile_data(BASE, SOURCE, approval)
    assert questions == []
    return result


def fixture(tmp_path, current):
    base = tmp_path / 'base'
    base.mkdir()
    for key, name in M.FILES.items():
        p = base / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(M.encoded(current[key]))
    source = tmp_path / 'source'
    source.mkdir()
    character = deepcopy(current['catalog']['Characters'][0])
    character.update(
        CharacterID='SYNTHETIC_CHARACTER',
        CharacterName='Künstlicher Testcharakter',
        SourceID='SYNTHETIC_SOURCE',
        MasterATK='100',
        MasterHP='1000',
        MasterDEF='100',
    )
    ark = deepcopy(current['catalog']['Arks'][0])
    ark.update(
        ArkID='SYNTHETIC_ARK',
        ArkName='<Test> & # Ark',
        SourceID='SYNTHETIC_SOURCE',
        ArkType='Solid',
        BaseATK='123',
        DataStatus='SYNTHETIC_NOT_FOR_RELEASE',
    )
    target = []
    for stat in ['STAT_ATK', 'STAT_HP', 'STAT_DEF']:
        row = deepcopy(table('guide_targets')[0])
        row.update(
            BuildProfileID='SYNTHETIC_PROFILE',
            CharacterID='SYNTHETIC_CHARACTER',
            StatID=stat,
            Minimum='123',
            RangeUpper=None,
            SourceQualifier=None,
            SourceID='SYNTHETIC_SOURCE',
            RetrievedAtUTC='2099-01-01T00:00:00Z',
            Unit='FLAT',
        )
        target.append(row)
    changed = deepcopy(
        next(
            r
            for r in current['catalog']['GuideTargets']
            if r['BuildProfileID'] == 'BUILD_AKANE_DEFAULT'
            and r['StatID'] == 'STAT_ATK'
        )
    )
    changed.update(
        Minimum=str(int(changed['Minimum']) + 1), RetrievedAtUTC='2099-01-01T00:00:00Z'
    )
    target.append(changed)
    console = deepcopy(table('console_masks')[0])
    console.update(
        CharacterID='SYNTHETIC_CHARACTER',
        ResearchCharacterID='CHAR_SYNTHETIC_CHARACTER',
        CharacterName='Künstlicher Testcharakter',
    )
    ark_type = deepcopy(table('character_ark_types')[0])
    ark_type.update(
        CharacterID='SYNTHETIC_CHARACTER',
        ResearchCharacterID='CHAR_SYNTHETIC_CHARACTER',
        CharacterName='Künstlicher Testcharakter',
        SourceID='SYNTHETIC_SOURCE',
        Source='https://example.invalid/synthetic',
        SourcePatch='SYNTHETIC_NOT_FOR_RELEASE',
    )
    effect = deepcopy(table('sets')[0])
    effect.update(
        SetID='SYNTHETIC_SET',
        SetName='Künstliches Testset',
        SourceID='SYNTHETIC_SOURCE',
    )
    for name, data in [
        ('characters', [character]),
        ('arks', [ark]),
        ('guide_targets', target),
        ('console_masks', [console]),
        ('character_ark_types', [ark_type]),
        ('sets', [effect]),
        (
            'sources',
            [
                {
                    'SourceID': 'SYNTHETIC_SOURCE',
                    'URL': 'https://example.invalid/synthetic',
                    'RetrievedAtUTC': '2099-01-01T00:00:00Z',
                }
            ],
        ),
    ]:
        write_rows(source / (name + '.tsv'), data)
    approval = {
        'format': 'NTE_DATENFREIGABE',
        'format_version': 1,
        'patch': 'SYNTHETIC_TEST_ONLY',
        'package_id': 'SYNTHETIC_NOT_FOR_RELEASE',
        'ruleset_id': 'SYNTHETIC_RULESET',
        'basis': {'katalog_sha256': M.digest((base / 'catalog.json').read_bytes())},
        'lieferung': manifest(source),
        'neue_kennungen': {
            'charaktere': ['SYNTHETIC_CHARACTER'],
            'arks': ['SYNTHETIC_ARK'],
            'sets': ['SYNTHETIC_SET'],
            'profile': [
                {
                    'id': 'SYNTHETIC_PROFILE',
                    'charakter': 'SYNTHETIC_CHARACTER',
                    'name': 'Künstliches Profil',
                }
            ],
        },
        'zusatzangaben': current['catalog']['DataPresentation']['Qualifiers'],
        'erwartet': {},
    }
    return base, source, approval


def test_approved_counts_and_frozen_source_values(current):
    approval = json.loads(APPROVAL.read_bytes())
    assert current['counts'] == approval['erwartet']
    _, again = M.compile_data(BASE, SOURCE, approval)
    for name in M.FILES:
        assert M.encoded(current[name]) == M.encoded(again[name])
    for row in current['catalog']['GuideTargets']:
        assert row['BuildProfileID'] in {
            p['BuildProfileID'] for p in current['catalog']['Profiles']
        }


def test_synthetic_additions_preserve_absent_objects(tmp_path, current):
    base, source, approval = fixture(tmp_path, current)
    questions, result = M.compile_data(base, source, approval)
    assert questions == []
    for group, key in [
        ('Characters', 'CharacterID'),
        ('Arks', 'ArkID'),
        ('Profiles', 'BuildProfileID'),
    ]:
        assert {r[key] for r in current['catalog'][group]} < {
            r[key] for r in result['catalog'][group]
        }
    assert (
        len(result['catalog']['GuideTargets'])
        == len(current['catalog']['GuideTargets']) + 3
    )
    assert (
        next(r for r in result['catalog']['Arks'] if r['ArkID'] == 'SYNTHETIC_ARK')[
            'ArkName'
        ]
        == '<Test> & # Ark'
    )
    assert any(
        r['SetID'] == 'SYNTHETIC_SET' for r in result['evidence']['current_sets']
    )
    assert any(
        r['character_id'] == 'SYNTHETIC_CHARACTER'
        for r in result['geometry']['characters']
    )
    assert any(
        r['CharacterID'] == 'SYNTHETIC_CHARACTER' for r in result['types']['Rows']
    )


def test_all_unapproved_identifiers_reported_together(tmp_path, current):
    base, source, approval = fixture(tmp_path, current)
    approval['neue_kennungen'] = {}
    questions, _ = M.compile_data(base, source, approval)
    ids = {r['locator'] for r in questions if r['code'] == 'NEW_ID'}
    assert {
        'SYNTHETIC_CHARACTER',
        'SYNTHETIC_ARK',
        'SYNTHETIC_SET',
        'SYNTHETIC_PROFILE',
    } <= ids


def test_six_errors_together_check_writes_only_questions(tmp_path, current):
    base, source, approval = fixture(tmp_path, current)
    targets = M.rows((source / 'guide_targets.tsv').read_bytes())
    targets[0]['SourceQualifier'] = 'UNAPPROVED_QUALIFIER'
    targets[0]['Minimum'] = 'NOT_A_NUMBER'
    conflict = deepcopy(targets[0])
    conflict['Minimum'] = '999'
    targets.append(conflict)
    targets[1]['CharacterID'] = 'AKANE'
    write_rows(source / 'guide_targets.tsv', targets)
    approval['lieferung'] = manifest(source)
    entries = M.rows((source / 'MANIFEST.tsv').read_bytes())
    entries[0]['SHA256'] = '0' * 64
    write_rows(source / 'MANIFEST.tsv', entries)
    approval['lieferung']['manifest_sha256'] = M.digest(
        (source / 'MANIFEST.tsv').read_bytes()
    )
    approval['erwartet'] = {'zielwerte': 0}
    before = {
        str(p.relative_to(tmp_path)): p.read_bytes()
        for p in tmp_path.rglob('*')
        if p.is_file()
    }
    questions, _ = M.compile_data(base, source, approval)
    assert {
        'QUALIFIER',
        'VALUE',
        'TIE',
        'SOURCE_HASH',
        'COUNT',
        'PROFILE_CHARACTER',
    } <= {r['code'] for r in questions}
    assert before == {
        str(p.relative_to(tmp_path)): p.read_bytes()
        for p in tmp_path.rglob('*')
        if p.is_file()
    }
    ap = tmp_path / 'approval.json'
    ap.write_bytes(M.encoded(approval))
    output = tmp_path / 'must_not_exist'
    q = tmp_path / 'FRAGEN_AN_REVIEW.md'
    run = subprocess.run(
        [
            sys.executable,
            str(ROOT / 'tools/update_game_data.py'),
            'check',
            '--base',
            str(base),
            '--source',
            str(source),
            '--approval',
            str(ap),
            '--output',
            str(output),
            '--questions',
            str(q),
        ],
        capture_output=True,
    )
    assert run.returncode == 2 and q.is_file() and not output.exists()
    assert len(q.read_text(encoding='utf-8').splitlines()) >= 6


@pytest.mark.parametrize(
    'field,value,code',
    [
        ('StatID', 'STAT_NOT_APPROVED', 'STAT'),
        ('Unit', 'UNKNOWN_UNIT', 'UNIT'),
        ('Minimum', 'NaN', 'VALUE'),
        ('RetrievedAtUTC', 'invalid date', 'DATE'),
    ],
)
def test_invalid_fields_do_not_build(tmp_path, current, field, value, code):
    base, source, approval = fixture(tmp_path, current)
    targets = M.rows((source / 'guide_targets.tsv').read_bytes())
    targets[0][field] = value
    write_rows(source / 'guide_targets.tsv', targets)
    approval['lieferung'] = manifest(source)
    questions, _ = M.compile_data(base, source, approval)
    assert code in {r['code'] for r in questions}


def test_missing_numeric_fact_is_unknown_not_question(tmp_path, current):
    base, source, approval = fixture(tmp_path, current)
    targets = M.rows((source / 'guide_targets.tsv').read_bytes())
    targets[0]['Minimum'] = None
    targets[0]['RangeUpper'] = None
    write_rows(source / 'guide_targets.tsv', targets)
    approval['lieferung'] = manifest(source)
    questions, result = M.compile_data(base, source, approval)
    assert questions == []
    assert (
        next(
            r
            for r in result['catalog']['GuideTargets']
            if r['BuildProfileID'] == 'SYNTHETIC_PROFILE'
            and r['StatID'] == targets[0]['StatID']
        )['Minimum']
        is None
    )


def test_character_only_supplement_does_not_remove_other_data(tmp_path, current):
    base, source, approval = fixture(tmp_path, current)
    only = tmp_path / 'only_character'
    only.mkdir()
    write_rows(
        only / 'characters.tsv', M.rows((source / 'characters.tsv').read_bytes())
    )
    approval['lieferung'] = manifest(only)
    questions, result = M.compile_data(base, only, approval)
    assert questions == []
    assert result['catalog']['GuideTargets'] == current['catalog'][
        'GuideTargets'
    ] or sorted(
        result['catalog']['GuideTargets'],
        key=lambda r: (r['BuildProfileID'], r['StatID']),
    ) == sorted(
        current['catalog']['GuideTargets'],
        key=lambda r: (r['BuildProfileID'], r['StatID']),
    )
    assert result['catalog']['Arks'] == current['catalog']['Arks'] or sorted(
        result['catalog']['Arks'], key=lambda r: r['ArkID']
    ) == sorted(current['catalog']['Arks'], key=lambda r: r['ArkID'])


def test_missing_date_remains_unknown_without_blocking_new_fact(tmp_path, current):
    base, source, approval = fixture(tmp_path, current)
    targets = M.rows((source / 'guide_targets.tsv').read_bytes())
    targets[0]['RetrievedAtUTC'] = None
    write_rows(source / 'guide_targets.tsv', targets)
    approval['lieferung'] = manifest(source)
    questions, result = M.compile_data(base, source, approval)
    assert questions == []
    assert (
        next(
            r
            for r in result['catalog']['GuideTargets']
            if r['BuildProfileID'] == 'SYNTHETIC_PROFILE'
            and r['StatID'] == targets[0]['StatID']
        )['RetrievedAtUTC']
        is None
    )


def test_older_supplement_never_rolls_back_known_newer_target(tmp_path, current):
    base, source, approval = fixture(tmp_path, current)
    targets = M.rows((source / 'guide_targets.tsv').read_bytes())
    changed = targets[-1]
    changed['RetrievedAtUTC'] = '2000-01-01T00:00:00Z'
    write_rows(source / 'guide_targets.tsv', targets)
    approval['lieferung'] = manifest(source)
    questions, result = M.compile_data(base, source, approval)
    assert questions == []
    expected = next(
        r
        for r in current['catalog']['GuideTargets']
        if r['BuildProfileID'] == changed['BuildProfileID']
        and r['StatID'] == changed['StatID']
    )
    assert (
        next(
            r
            for r in result['catalog']['GuideTargets']
            if r['BuildProfileID'] == changed['BuildProfileID']
            and r['StatID'] == changed['StatID']
        )
        == expected
    )


def test_empty_source_table_keeps_its_column_contract(tmp_path, current):
    base, source, approval = fixture(tmp_path, current)
    (source / 'guide_priorities.tsv').write_text(
        'BuildProfileID\tPriorityKind\n', encoding='utf-8', newline='\n'
    )
    approval['lieferung'] = manifest(source)
    questions, result = M.compile_data(base, source, approval)
    assert questions == []
    assert result['payload']['tables']['guide_priorities.tsv'] == {
        'columns': ['BuildProfileID', 'PriorityKind'],
        'rows': [],
    }


def test_missing_font_glyph_is_reported_not_replaced():
    spec = importlib.util.spec_from_file_location(
        'font_glyph_report', ROOT / 'tools/font_glyphs.py'
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    c = {'Characters': [{'CharacterName': 'A🥝'}]}
    report = module.missing_catalog_glyphs({ord('A'): 'A'}, c)
    assert report[0]['name'] == 'A🥝' and report[0]['missing_codepoints'] == ['U+1F95D']
    assert c['Characters'][0]['CharacterName'] == 'A🥝'


def test_equal_age_delivery_cannot_silently_replace_existing_fact(tmp_path, current):
    base, source, approval = fixture(tmp_path, current)
    changed = next(
        r
        for r in current['catalog']['GuideTargets']
        if r['BuildProfileID'] == 'BUILD_AKANE_DEFAULT' and r['StatID'] == 'STAT_ATK'
    ).copy()
    changed['Minimum'] = str(int(changed['Minimum']) + 1)
    write_rows(source / 'guide_targets.tsv', [changed])
    approval['lieferung'] = manifest(source)
    questions, result = M.compile_data(base, source, approval)
    assert any(
        q['code'] == 'TIE' and 'Bestand und Lieferung' in q['message']
        for q in questions
    )


def test_missing_set_name_glyph_is_reported_without_replacement():
    spec = importlib.util.spec_from_file_location(
        'font_glyph_report_sets', ROOT / 'tools/font_glyphs.py'
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    value = {'Sets': [{'SetName': 'S🥝'}]}
    result = module.missing_catalog_glyphs({ord('S'): 'S'}, value)
    assert result[0]['name'] == 'S🥝' and result[0]['missing_codepoints'] == ['U+1F95D']
    assert value['Sets'][0]['SetName'] == 'S🥝'


@pytest.mark.parametrize(
    'case', ['duplicate', 'number', 'type', 'console', 'upper', 'empty']
)
def test_2d5_review_cases(tmp_path, current, case):
    base, source, approval = fixture(tmp_path, current)

    def read(name):
        return M.rows((source / (name + '.tsv')).read_bytes())

    if case == 'duplicate':
        data = read('characters')
        other = deepcopy(data[0])
        other['MasterATK'] = '999'
        write_rows(source / 'characters.tsv', data + [other])
    elif case == 'number':
        data = read('arks')
        data[0]['BaseATK'] = 'abc'
        write_rows(source / 'arks.tsv', data)
    elif case == 'type':
        data = read('character_ark_types')
        other = deepcopy(data[0])
        other['ArkType'] = 'Gas' if other['ArkType'] != 'Gas' else 'Solid'
        write_rows(source / 'character_ark_types.tsv', data + [other])
    elif case == 'console':
        data = read('console_masks')
        data[0]['CountercheckType'] = '3'
        data[0]['MaskID'] = 'CONSOLE_MASK_TYPE_1'
        write_rows(source / 'console_masks.tsv', data)
    elif case == 'upper':
        data = deepcopy(current['catalog']['GuideTargets'][0])
        data['RangeUpper'] = str(int(data['Minimum']) + 99)
        data['RetrievedAtUTC'] = '2099-01-01T00:00:00Z'
        write_rows(source / 'guide_targets.tsv', [data])
    else:
        row = deepcopy(current['catalog']['Characters'][0])
        row.update(MasterHP=None, MasterATK=None, RetrievedAtUTC='2000-01-01T00:00:00Z')
        write_rows(source / 'characters.tsv', read('characters') + [row])
    approval['lieferung'] = manifest(source)
    questions, result = M.compile_data(base, source, approval)
    if case in ('duplicate', 'number', 'type', 'console'):
        assert any(
            q['code']
            == {
                'duplicate': 'DUPLICATE_CONFLICT',
                'number': 'NUMBER',
                'type': 'DUPLICATE_CONFLICT',
                'console': 'CONSOLE_CONFLICT',
            }[case]
            for q in questions
        )
    elif case == 'upper':
        assert not questions
        assert result['counts']['zielwerte_geaendert'] == 1
        assert result['counts']['zielwerte_gleich'] == 0
    else:
        assert not questions
        actual = next(
            r
            for r in result['catalog']['Characters']
            if r['CharacterID'] == row['CharacterID']
        )
        expected = current['catalog']['Characters'][0]
        assert actual['MasterATK'] == expected['MasterATK']
        assert actual['MasterHP'] == expected['MasterHP']


def test_2d5_rebuild_matches_delivered_bytes(current):
    for key, name in M.FILES.items():
        assert (
            M.encoded(current[key])
            == (ROOT / 'tests/fixtures/data_update_2d5_assets' / name).read_bytes()
        )


@pytest.mark.parametrize('change_old', [False, True])
def test_2d5_equivalence_requires_actual_unchanged_values(
    tmp_path, current, change_old
):
    base, source, approval = fixture(tmp_path, current)
    data = M.rows((source / 'guide_targets.tsv').read_bytes())
    if not change_old:
        data = [r for r in data if r['BuildProfileID'] == 'SYNTHETIC_PROFILE']
    write_rows(source / 'guide_targets.tsv', data)
    approval['lieferung'] = manifest(source)
    approval['vorhandene_werte_unveraendert'] = True
    questions, result = M.compile_data(base, source, approval)
    if change_old:
        assert any(q['code'] == 'EQUIVALENCE' for q in questions)
        assert 'EquivalentDataStamps' not in result['catalog']
    else:
        assert not questions
        assert {
            'package_id': current['catalog']['PackageID'],
            'package_sha256': current['catalog']['PayloadSHA256'],
        } in result['catalog']['EquivalentDataStamps']


@pytest.mark.parametrize('conflict', [False, True])
def test_2d5_names_table_is_optional_and_conflicts_are_questions(
    tmp_path, current, conflict
):
    base, source, approval = fixture(tmp_path, current)
    row = {
        'ObjectKind': 'ARK',
        'ObjectID': 'SYNTHETIC_ARK',
        'Language': 'de',
        'DisplayName': 'Künstlicher Testname',
        'SourceObjectID': 'SYNTHETIC_SOURCE_OBJECT',
        'SourceID': 'SYNTHETIC_SOURCE',
        'RetrievedAtUTC': '2099-01-01T00:00:00Z',
        'EvidenceClass': 'SYNTHETIC_TEST_ONLY',
        'SourcePatch': 'SYNTHETIC',
        'DataStatus': 'SYNTHETIC_TEST_ONLY',
    }
    rows = [row]
    if conflict:
        rows.append({**row, 'DisplayName': 'Anderer künstlicher Testname'})
    write_rows(source / 'names.tsv', rows)
    approval['lieferung'] = manifest(source)
    questions, result = M.compile_data(base, source, approval)
    if conflict:
        assert any(q['code'] == 'NAME_CONFLICT' for q in questions)
    else:
        assert not questions
        assert result['catalog']['Names'] == rows


@pytest.mark.parametrize('case', ['older', 'newer', 'same', 'empty', 'clear'])
def test_2d5_character_chronology_and_explicit_clear(tmp_path, current, case):
    base, source, approval = fixture(tmp_path, current)
    catalog = json.loads((base / 'catalog.json').read_bytes())
    old = catalog['Characters'][0]
    old['RetrievedAtUTC'] = '2090-01-01T00:00:00Z'
    (base / 'catalog.json').write_bytes(M.encoded(catalog))
    approval['basis']['katalog_sha256'] = M.digest((base / 'catalog.json').read_bytes())
    row = deepcopy(old)
    row['RetrievedAtUTC'] = {
        'older': '2080-01-01T00:00:00Z',
        'same': '2090-01-01T00:00:00Z',
    }.get(case, '2100-01-01T00:00:00Z')
    row['MasterATK'] = None if case in ('empty', 'clear') else '999'
    data = M.rows((source / 'characters.tsv').read_bytes())
    write_rows(source / 'characters.tsv', data + [row])
    if case == 'clear':
        approval['entfernte_werte'] = [
            {'table': 'characters', 'id': row['CharacterID'], 'field': 'MasterATK'}
        ]
    approval['lieferung'] = manifest(source)
    questions, result = M.compile_data(base, source, approval)
    if case == 'same':
        assert any(q['code'] == 'SAME_AGE_CONFLICT' for q in questions)
    else:
        assert not questions
        found = next(
            r
            for r in result['catalog']['Characters']
            if r['CharacterID'] == row['CharacterID']
        )
        assert found['MasterATK'] == (
            '999' if case == 'newer' else None if case == 'clear' else old['MasterATK']
        )


def test_2d5_unknown_table_is_copied_and_named_unused(tmp_path, current):
    base, source, approval = fixture(tmp_path, current)
    extra = source / 'puka_levels.tsv'
    write_rows(extra, [{'ObjectID': 'SYNTHETIC_ONLY', 'Value': '123'}])
    approval['lieferung'] = manifest(source)
    approval_path = tmp_path / 'approval.json'
    approval_path.write_bytes(M.encoded(approval))
    output = tmp_path / 'built'
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / 'tools/update_game_data.py'),
            'build',
            '--base',
            str(base),
            '--source',
            str(source),
            '--approval',
            str(approval_path),
            '--output',
            str(output),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert (output / 'source/puka_levels.tsv').read_bytes() == extra.read_bytes()
    report = (output / 'DATENBERICHT.md').read_text(encoding='utf-8')
    assert 'Noch nicht verwendet: puka_levels.tsv' in report
    assert 'SAME' not in report


def test_2d5_conflicting_source_with_unknown_history_is_question(tmp_path, current):
    base, source, approval = fixture(tmp_path, current)
    known = next(
        (k, v)
        for k, v in current['catalog']['DataPresentation']['Sources'].items()
        if v.get('URL')
    )
    write_rows(
        source / 'sources.tsv',
        [
            {
                'SourceID': known[0],
                'URL': 'https://example.invalid/changed',
                'RetrievedAtUTC': '2100-01-01T00:00:00Z',
            }
        ],
    )
    approval['lieferung'] = manifest(source)
    questions, _ = M.compile_data(base, source, approval)
    assert any(q['code'] == 'SOURCE_HISTORY' for q in questions)
