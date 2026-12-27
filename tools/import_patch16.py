"""Deterministic manifest-bound Patch1.6 import; no network, no inference."""

import argparse, csv, hashlib, io, json, sys, zipfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from nte_gear_optimizer_app.stat_aliases import canonical_stat

MANIFEST_SHA = 'F0DD7C8FEF3E1387790B34DD3BFF9C2CC8EA131CE5422EE73AC909262C044C92'
BASE_SHA = 'AD5B3E153F7FC3CF15CD86B87A75070314E5BB2B92F49463D07A0D5EC8FC0417'
BASE_CATALOG_SHA = 'B926934682FCA113F5E0D5AAEEBCDF80EA80F36189F848931E52B1302740F0AF'


def sha(b):
    return hashlib.sha256(b).hexdigest().upper()


def serialize(v):
    return (json.dumps(v, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode(
        'utf-8'
    )


def table(b):
    t = b.decode('utf-8')
    if t.startswith('\ufeff') or '\r' in t:
        raise ValueError('Expected UTF8 LF without BOM')
    rd = csv.DictReader(io.StringIO(t), delimiter='\t')
    columns = rd.fieldnames
    if not columns or len(columns) != len(set(columns)):
        raise ValueError('Duplicate/empty columns')
    rows = []
    for row in rd:
        if None in row or None in row.values():
            raise ValueError('Row width')
        rows.append({k: None if v == '' else v for k, v in row.items()})
    return {'columns': columns, 'rows': rows}


def convert(source, snapshot):
    manifest = (source / 'MANIFEST.tsv').read_bytes()
    if sha(manifest) != MANIFEST_SHA:
        raise ValueError('Source manifest mismatch')
    entries = table(manifest)['rows']
    assert len(entries) == 59
    tables = {}
    provenance = []
    for row in entries:
        n = row['Name']
        p = source / n
        if not p.resolve().is_relative_to(source.resolve()):
            raise ValueError('Unsafe source path')
        raw = p.read_bytes()
        if sha(raw) != row['SHA256'].upper() or len(raw) != int(row['Bytes']):
            raise ValueError('Source mismatch: ' + n)
        provenance.append({'file': n, 'sha256': sha(raw), 'bytes': len(raw)})
        if n.endswith('.tsv'):
            tables[n] = table(raw)
    aliases = {
        r['AliasStatID']: r['CanonicalStatID']
        for r in tables['stat_aliases.tsv']['rows']
    }
    assert aliases == {v: canonical_stat(v) for v in aliases} and len(aliases) == 2
    payload = {
        'schema_version': '1',
        'patch': '1.6',
        'package_id': 'NTE_PATCH_1.6',
        'ruleset_id': 'NTE_V029_PATCH_1_6_R1',
        'source_manifest_sha256': MANIFEST_SHA,
        'provenance': provenance,
        'tables': tables,
        'decisions': {
            'damage_formula': 'UNCHANGED_FROM_1_5',
            'authority': 'REVIEW_RESEARCH_PATCH16_NACHBESSERUNG_v029_REV0',
            'branches': 'HISTORICAL_1_4_UNVERIFIED_FOR_1_6',
            'unknowns': 'DO_NOT_BLOCK_UNRELATED_OUTPUTS',
        },
    }
    if snapshot.suffix == '.json':
        if sha(snapshot.read_bytes()) != BASE_CATALOG_SHA:
            raise ValueError('Base catalogue mismatch')
        base = json.loads(snapshot.read_bytes())
    else:
        if sha(snapshot.read_bytes()) != BASE_SHA:
            raise ValueError('Base snapshot mismatch')
        with zipfile.ZipFile(snapshot) as z:
            base = json.loads(z.read('src/nte_gear_optimizer_app/assets/catalog.json'))
    catalog = json.loads(serialize(base))
    latest = {}
    for row in tables['guide_targets.tsv']['rows']:
        row = {**row, 'StatID': canonical_stat(row['StatID'])}
        key = (row['BuildProfileID'], row['StatID'])
        at = datetime.fromisoformat(row['RetrievedAtUTC'].replace('Z', '+00:00'))
        if key not in latest or at > latest[key][0]:
            latest[key] = (at, row)
        elif at == latest[key][0] and row != latest[key][1]:
            # Only equal-latest rows affect the result. Historical ties remain
            # preserved in payload; a newer observation may supersede them.
            latest[key] = (at, latest[key][1], row)
    for key, v in latest.items():
        if len(v) > 2:
            raise ValueError('Conflicting newest target: ' + str(key))
    targets = [v[1] for k, v in sorted(latest.items())]
    assert len(targets) == 192
    old = {
        (r['BuildProfileID'], canonical_stat(r['StatID'])): r
        for r in base['GuideTargets']
    }
    same = set(old) & set(latest)
    assert len(same) == 108 and len(set(latest) - set(old)) == 84
    assert all(old[k]['Minimum'] == latest[k][1]['Minimum'] for k in same)
    assert len({r['BuildProfileID'] for r in targets}) == 30
    catalog.update(
        Patch='1.6',
        PayloadSHA256=sha(serialize(payload)),
        RulesetID='NTE_V029_PATCH_1_6_R1',
        GuideTargets=targets,
        Characters=tables['characters.tsv']['rows'],
        Arks=tables['arks.tsv']['rows'],
        BranchesSourcePatch='1.4',
        BranchesDataStatus='UNVERIFIED_FOR_1_6',
    )
    assert len(catalog['Characters']) == 27 and len(catalog['Arks']) == 3
    # Current-release classification is an explicit Builder-order decision;
    # old numeric facts and their original SourcePatch stay untouched.
    for row in catalog['Arks']:
        if row['ArkID'] == 'ARK_DOTTED_HORIZON':
            row['ReleaseStatus'] = 'CURRENT_PER_REVIEW_2D3'
            row['DataStatus'] = 'HISTORICAL_VALUES_NOT_RECHECKED_FOR_1_6'
    profiles = catalog['Profiles']
    known = {r['BuildProfileID'] for r in profiles}
    for row in profiles:
        if row.get('Name') in ('Guide 1.5', 'Default'):
            row['Name'] = 'Standard'
    for ident, char, name in [
        ('BUILD_NITSA_DEFAULT', 'NITSA', 'Standard'),
        ('BUILD_EXE_DEFAULT', 'EXE', 'Standard'),
        ('BUILD_DAFFODILL_A2_A3_A5', 'DAFFODILL', 'Erwachen 2+, A3 und A5'),
    ]:
        assert ident not in known
        target = next(t for t in targets if t['BuildProfileID'] == ident)
        profiles.append(
            {
                'BuildProfileID': ident,
                'CharacterID': char,
                'Name': name,
                'SourceStatus': target['DataStatus'],
                'Source': target['SourceID'],
            }
        )
    assert (
        len(profiles) == 32
        and catalog['Branches'] == base['Branches']
        and len(catalog['Branches']) == 74
    )
    assert {r['BuildProfileID'] for r in profiles} - {
        r['BuildProfileID'] for r in targets
    } == {'BUILD_BLACKBIRD_TBD', 'BUILD_LINKO_TBD'}
    return (
        payload,
        catalog,
        {
            'targets': 192,
            'profiles': 32,
            'characters': 27,
            'branches': 74,
            'existing_same_minimum': 108,
            'new_targets': 84,
        },
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument('source', type=Path)
    p.add_argument('snapshot', type=Path)
    p.add_argument('output', type=Path)
    a = p.parse_args()
    payload, catalog, counts = convert(a.source, a.snapshot)
    a.output.mkdir(parents=True, exist_ok=False)
    for n, v in [
        ('payload.json', payload),
        ('catalog.json', catalog),
        ('counts.json', counts),
    ]:
        with (a.output / n).open('xb') as f:
            f.write(serialize(v))
    assert tuple(map(serialize, (payload, catalog, counts))) == tuple(
        map(serialize, convert(a.source, a.snapshot))
    )
    print(
        json.dumps(
            {
                'status': 'PASS_DETERMINISTIC_IMPORT_AND_REVIEW_COUNTS',
                'counts': counts,
                'payload_sha256': sha(serialize(payload)),
            }
        )
    )


if __name__ == '__main__':
    main()
