"""Patch1.6 delivery verifier, Revision1, 2026-12-25. Standard library only.
Reads delivery and bound1.5 baseline; writes no files. JSON report on stdout.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

BASELINE_MANIFEST_SHA256 = '2e11c047b2643a32d106a3361282bab41fccdd95c1947ecfa7e2bf048fc0cd2b'
DEFAULT_BASELINE = Path(r'D:\NTE Research Audit Claude\research\v029_patch15\stand_20261125_03\delivery_REV_4')
OPERATIONAL_TABLES = {
    'characters.tsv', 'character_components.tsv', 'character_counterchecks.tsv',
    'guide_targets.tsv', 'guide_priorities.tsv', 'guide_arc_rankings.tsv',
    'arks.tsv', 'ark_mixing.tsv', 'ark_level_observations.tsv',
    'ark_level_gaps.tsv', 'ark_effect_context.tsv', 'console_masks.tsv',
    'character_ark_types.tsv', 'modules.tsv', 'cartridges.tsv', 'sets.tsv',
}
OBJECT_COLUMNS = {
    'CharacterID', 'ResearchCharacterID', 'CharacterName', 'ArkID', 'ArkName',
    'CanonicalArkID', 'ObjectID', 'OwnerID', 'EntityID', 'BuildProfileID',
}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def split_tsv(data, name, errors):
    if data.startswith(b'\xef\xbb\xbf'):
        errors.append({'code': 'BOM', 'file': name})
    if b'\r' in data:
        errors.append({'code': 'CR_LINE_ENDING', 'file': name})
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError:
        errors.append({'code': 'INVALID_UTF8', 'file': name})
        return [], []
    lines = text.splitlines()
    if not lines:
        errors.append({'code': 'EMPTY_TSV', 'file': name})
        return [], []
    header = lines[0].split('\t')
    if len(set(header)) != len(header):
        errors.append({'code': 'DUPLICATE_COLUMN', 'file': name})
    rows = []
    for number, line in enumerate(lines[1:], 2):
        fields = line.split('\t')
        if len(fields) != len(header):
            errors.append({'code': 'COLUMN_COUNT', 'file': name, 'line': number})
            continue
        rows.append(dict(zip(header, fields)))
    return header, rows

def future(value):
    upper = value.upper()
    if re.search(r'(?<![A-Z])(ELLIE|SINCLAIR)(?![A-Z])', upper):
        return True
    compact = re.sub(r'[^A-Z0-9]', '', upper)
    return 'THEFLOWERTHEATER' in compact


def correction_errors(parsed, baseline):
    errors = []
    def fail(code, **details):
        errors.append(dict(code=code, **details))
    target_rows = parsed.get('guide_targets.tsv', ([], []))[1]
    old_count = len(baseline.get('guide_targets.tsv', b'').decode('utf-8').splitlines()) - 1
    old_count = max(0, old_count)
    seen = set()
    for i, row in enumerate(target_rows[old_count:], old_count + 2):
        if not row.get('BuildProfileID', '').strip():
            fail('NEW_TARGET_PROFILE_MISSING', file='guide_targets.tsv', row=i)
        if row.get('StatID') in {'STAT_CYCLE', 'STAT_BREAK'}:
            fail('NEW_TARGET_NONCANONICAL_STAT', file='guide_targets.tsv', row=i)
        key = tuple(row.get(k, '') for k in ('BuildProfileID', 'StatID', 'SourceID'))
        if key in seen:
            fail('NEW_TARGET_DUPLICATE_KEY', file='guide_targets.tsv', row=i, key=key)
        seen.add(key)
    aliases = parsed.get('stat_aliases.tsv', ([], []))[1]
    expected_aliases = {('STAT_CYCLE', 'STAT_CYCLE_INTENSITY'), ('STAT_BREAK', 'STAT_BREAK_INTENSITY')}
    actual_aliases = {(r.get('AliasStatID'), r.get('CanonicalStatID')) for r in aliases}
    if len(aliases) != 2 or actual_aliases != expected_aliases:
        fail('STAT_ALIAS_MAPPING_INVALID', file='stat_aliases.tsv')
    expected = {
        'CRIT_RATE': ['10', '12.5', '15', '17.5', '20'],
        'MENTAL_DMG': ['16', '20', '24', '28', '32'],
        'PSYCHE_DMG': ['16', '20', '24', '28', '32'],
        'CRIT_DMG': ['48', '60', '72', '84', '96'],
    }
    mixing = [r for r in parsed.get('ark_mixing.tsv', ([], []))[1] if r.get('ArkID') == 'ARK_E8_Q']
    keys = [(r.get('MixingLevel'), r.get('Field')) for r in mixing]
    required = {(str(rank), field) for rank in range(1, 6) for field in expected}
    if len(mixing) != 20 or len(set(keys)) != 20 or set(keys) != required:
        fail('E8_MIXING_COVERAGE_INVALID', file='ark_mixing.tsv')
    from decimal import Decimal, InvalidOperation
    for r in mixing:
        rank, field = r.get('MixingLevel', ''), r.get('Field', '')
        if (rank, field) not in required:
            continue
        try:
            ok = Decimal(r.get('Value', '')) == Decimal(expected[field][int(rank) - 1])
        except (InvalidOperation, ValueError):
            ok = False
        if not ok or r.get('Unit') != 'PERCENT_POINTS':
            fail('E8_MIXING_VALUE_INVALID', file='ark_mixing.tsv', rank=rank, field=field)
    consoles = [r for r in parsed.get('console_masks.tsv', ([], []))[1] if r.get('CharacterID') == 'NITSA']
    blocked = {(1, 1), (3, 4), (4, 3), (4, 4), (5, 5)}
    if len(consoles) != 1:
        fail('NITSA_CONSOLE_ROW_INVALID', file='console_masks.tsv')
    else:
        row = consoles[0]
        text = row.get('BlockedCellsOneBased', '')
        cells = re.findall(r'\((\d+),(\d+)\)', text)
        coords = [(int(a), int(b)) for a, b in cells]
        format_ok = bool(re.fullmatch(r'\(\d+,\d+\)(;\(\d+,\d+\))*', text))
        if not format_ok or len(coords) != 5 or set(coords) != blocked:
            fail('NITSA_BLOCKED_CELLS_INVALID', file='console_masks.tsv')
        if row.get('UsableCellCount') != '20':
            fail('NITSA_USABLE_COUNT_INVALID', file='console_masks.tsv')
    return errors

def validate(files, baseline):
    errors = []
    parsed = {}
    counts = {'tsv_files': 0, 'baseline_prefixes': 0, 'new_rows_with_source': 0,
              'operational_object_values': 0, 'official_ark_rows': 0}
    for name, data in files.items():
        if name.endswith('.tsv') and name != 'MANIFEST.tsv':
            parsed[name] = split_tsv(data, name, errors)
            counts['tsv_files'] += 1
    source_rows = parsed.get('sources.tsv', ([], []))[1]
    source_ids = {row.get('SourceID', '') for row in source_rows}
    source_ids.discard('')
    for name, old in baseline.items():
        if not name.endswith('.tsv') or name == 'MANIFEST.tsv':
            continue
        new = files.get(name)
        if new is None:
            errors.append({'code': 'BASELINE_FILE_MISSING', 'file': name})
        elif not new.startswith(old):
            errors.append({'code': 'BASELINE_PREFIX_CHANGED', 'file': name})
        else:
            counts['baseline_prefixes'] += 1
    for name, (header, rows) in parsed.items():
        old_count = max(0, len(baseline[name].decode('utf-8').splitlines()) - 1) if name in baseline else 0
        for index, row in enumerate(rows):
            if index >= old_count and 'SourceID' in header and name != 'sources.tsv':
                identifier = row.get('SourceID', '')
                if not identifier or identifier not in source_ids:
                    errors.append({'code': 'NEW_ROW_SOURCE_UNRESOLVED', 'file': name,
                                   'row': index + 2, 'SourceID': identifier})
                else:
                    counts['new_rows_with_source'] += 1
            if name in OPERATIONAL_TABLES:
                for column in OBJECT_COLUMNS & row.keys():
                    counts['operational_object_values'] += 1
                    if future(row[column]):
                        errors.append({'code': 'FORBIDDEN_FUTURE_OBJECT', 'file': name,
                                       'row': index + 2, 'column': column, 'value': row[column]})
            if name == 'arks.tsv':
                key = re.sub(r'[^A-Z0-9]', '', row.get('ArkID', '').upper())
                label = row.get('ArkName', '')
                is_target = key.endswith(('E8Q', 'EGQ')) or label.casefold() in ('e8=q#', 'eg=q#')
                if is_target:
                    counts['official_ark_rows'] += 1
                    if label != 'e8=Q#':
                        errors.append({'code': 'OFFICIAL_ARK_NAME_CHANGED', 'file': name,
                                       'row': index + 2, 'value': label})
    if counts['official_ark_rows'] == 0:
        errors.append({'code': 'OFFICIAL_ARK_NOT_PRESENT', 'file': 'arks.tsv'})
    errors.extend(correction_errors(parsed, baseline))
    return {'pass': not errors, 'counts': counts, 'errors': errors}

def selftests():
    base = {
        'sources.tsv': b'SourceID\tURL\nS0\thttps://example.invalid/old\n',
        'characters.tsv': b'CharacterID\tCharacterName\tSourceID\nZERO\tZero\tS0\n',
        'arks.tsv': b'ArkID\tArkName\tSourceID\nARK_OLD\tOld\tS0\n',
    }
    good = dict(base)
    good['sources.tsv'] += b'S1\thttps://example.invalid/synthetic\n'
    good['characters.tsv'] += b'NITSA\tNitsa\tS1\n'
    good['arks.tsv'] += b'ARK_E8_Q\te8=Q#\tS1\n'
    good['guide_targets.tsv'] = b'BuildProfileID\tStatID\tSourceID\nBUILD_TEST\tSTAT_CYCLE_INTENSITY\tS1\n'
    good['stat_aliases.tsv'] = b'AliasStatID\tCanonicalStatID\tSourceID\nSTAT_CYCLE\tSTAT_CYCLE_INTENSITY\tS1\nSTAT_BREAK\tSTAT_BREAK_INTENSITY\tS1\n'
    good['console_masks.tsv'] = b'CharacterID\tBlockedCellsOneBased\tUsableCellCount\tSourceID\nNITSA\t(1,1);(3,4);(4,3);(4,4);(5,5)\t20\tS1\n'
    good['ark_mixing.tsv'] = b'ArkID\tMixingLevel\tField\tValue\tUnit\tSourceID\n'
    fixture_values = {'CRIT_RATE':['10','12.5','15','17.5','20'], 'MENTAL_DMG':['16','20','24','28','32'], 'PSYCHE_DMG':['16','20','24','28','32'], 'CRIT_DMG':['48','60','72','84','96']}
    for rank in range(1,6):
        for field, values in fixture_values.items():
            good['ark_mixing.tsv'] += f'ARK_E8_Q\t{rank}\t{field}\t{values[rank-1]}\tPERCENT_POINTS\tS1\n'.encode()
    outcome = validate(good, base)
    assert outcome['pass'], outcome
    mutations = []
    bad = dict(good)
    bad['characters.tsv'] = bad['characters.tsv'].replace(b'ZERO\tZero', b'ZERO\tChanged', 1)
    mutations.append(('baseline_mutation', bad, 'BASELINE_PREFIX_CHANGED'))
    bad = dict(good)
    bad['arks.tsv'] = bad['arks.tsv'].replace(b'e8=Q#\tS1', b'e8=Q#\tMISSING')
    mutations.append(('unknown_source', bad, 'NEW_ROW_SOURCE_UNRESOLVED'))
    bad = dict(good)
    bad['characters.tsv'] += b'CHAR_ELLIE\tEllie\tS1\n'
    mutations.append(('future_object', bad, 'FORBIDDEN_FUTURE_OBJECT'))
    bad = dict(good)
    bad['arks.tsv'] = bad['arks.tsv'].replace(b'e8=Q#', b'E8=Q#')
    mutations.append(('name_case', bad, 'OFFICIAL_ARK_NAME_CHANGED'))
    bad = dict(good)
    bad['guide_targets.tsv'] = bad['guide_targets.tsv'].replace(b'BUILD_TEST', b'')
    mutations.append(('missing_target_profile', bad, 'NEW_TARGET_PROFILE_MISSING'))
    for old_stat, new_stat in [(b'STAT_CYCLE_INTENSITY',b'STAT_CYCLE'),(b'STAT_CYCLE_INTENSITY',b'STAT_BREAK')]:
        bad = dict(good)
        bad['guide_targets.tsv'] = bad['guide_targets.tsv'].replace(old_stat,new_stat)
        mutations.append(('noncanonical_'+new_stat.decode(),bad,'NEW_TARGET_NONCANONICAL_STAT'))
    bad = dict(good)
    bad['guide_targets.tsv'] += bad['guide_targets.tsv'].splitlines(keepends=True)[1]
    mutations.append(('duplicate_target_key',bad,'NEW_TARGET_DUPLICATE_KEY'))
    bad = dict(good)
    bad['ark_mixing.tsv'] = b'\n'.join(line for line in bad['ark_mixing.tsv'].split(b'\n') if not line.startswith(b'ARK_E8_Q\t3\t'))
    mutations.append(('missing_mixing_rank',bad,'E8_MIXING_COVERAGE_INVALID'))
    bad = dict(good)
    bad['ark_mixing.tsv'] = bad['ark_mixing.tsv'].replace(b'\t2\tCRIT_RATE\t12.5\t',b'\t2\tCRIT_RATE\t13\t')
    mutations.append(('wrong_observed_mixing_value',bad,'E8_MIXING_VALUE_INVALID'))
    bad = dict(good)
    bad['console_masks.tsv'] = bad['console_masks.tsv'].replace(b';(5,5)',b'')
    mutations.append(('missing_blocked_cell',bad,'NITSA_BLOCKED_CELLS_INVALID'))
    bad = dict(good)
    bad['console_masks.tsv'] = bad['console_masks.tsv'].replace(b'\t20\t',b'\t21\t')
    mutations.append(('wrong_usable_cell_count',bad,'NITSA_USABLE_COUNT_INVALID'))
    bad = dict(good)
    bad['stat_aliases.tsv'] = bad['stat_aliases.tsv'].replace(b'STAT_CYCLE_INTENSITY',b'STAT_HP')
    mutations.append(('wrong_alias_mapping',bad,'STAT_ALIAS_MAPPING_INVALID'))
    results = []
    for name, files, expected in mutations:
        actual = validate(files, base)
        found = expected in {row['code'] for row in actual['errors']}
        results.append({'name': name, 'expected_error': expected, 'detected': found,
                        'actual_errors': actual['errors']})
    return {'pass': all(x['detected'] for x in results), 'negative_count': len(results), 'results': results}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('delivery', nargs='?', type=Path)
    parser.add_argument('--baseline', type=Path, default=DEFAULT_BASELINE)
    parser.add_argument('--selftest-only', action='store_true')
    args = parser.parse_args()
    tests = selftests()
    result = {'program_revision': 1, 'selftests': tests}
    if args.selftest_only:
        result['pass'] = tests['pass']
    else:
        if args.delivery is None:
            parser.error('delivery path required unless --selftest-only')
        manifest = args.baseline / 'MANIFEST.tsv'
        errors = []
        if sha(manifest.read_bytes()) != BASELINE_MANIFEST_SHA256:
            errors.append({'code': 'BASELINE_MANIFEST_HASH_MISMATCH'})
        header, entries = split_tsv(manifest.read_bytes(), 'baseline/MANIFEST.tsv', errors)
        baseline = {}
        for row in entries:
            candidate = (args.baseline / row['Name']).resolve()
            if not candidate.is_relative_to(args.baseline.resolve()):
                errors.append({'code': 'BASELINE_PATH_ESCAPE', 'file': row['Name']})
                continue
            data = candidate.read_bytes()
            if len(data) != int(row['Bytes']) or sha(data) != row['SHA256'].lower():
                errors.append({'code': 'BASELINE_FILE_HASH_MISMATCH', 'file': row['Name']})
            baseline[row['Name']] = data
        files = {p.name: p.read_bytes() for p in args.delivery.iterdir() if p.is_file()}
        result['baseline_binding_errors'] = errors
        result['delivery'] = validate(files, baseline) if not errors else {'pass': False, 'errors': errors}
        result['pass'] = tests['pass'] and not errors and result['delivery']['pass']
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['pass'] else 1

if __name__ == '__main__':
    sys.exit(main())
