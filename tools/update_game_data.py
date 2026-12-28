"""Offline, approval-bound catalogue compiler. No patch-specific identifiers."""

from __future__ import annotations

import argparse
from copy import deepcopy
import csv
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import io
import json
import re
from pathlib import Path
import shutil
from urllib.parse import urlparse
import zipfile


ASSETS = 'src/nte_gear_optimizer_app/assets/'
FILES = {
    'catalog': 'catalog.json',
    'geometry': 'console/console_geometry.json',
    'types': 'character_ark_types.json',
    'evidence': 'inventory/catalogue_evidence.json',
}


def encoded(value):
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n'
    ).encode('utf-8')


def digest(raw):
    return hashlib.sha256(raw).hexdigest().upper()


def rows(raw):
    text = raw.decode('utf-8')
    if text.startswith('\ufeff') or '\r' in text:
        raise ValueError('UTF-8 ohne BOM und mit LF erforderlich')
    reader = csv.DictReader(io.StringIO(text), delimiter='\t')
    if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise ValueError('Spalten fehlen oder sind doppelt')
    result = list(reader)
    if any(None in r or None in r.values() for r in result):
        raise ValueError('Zeile hat eine falsche Spaltenzahl')
    return [{k: None if v == '' else v for k, v in r.items()} for r in result]


def base_assets(path):
    path = Path(path)
    if path.suffix == '.zip':
        with zipfile.ZipFile(path) as archive:
            return {k: json.loads(archive.read(ASSETS + v)) for k, v in FILES.items()}
    # A directory is an explicit complete base asset bundle, never implicit repo data.
    return {k: json.loads((path / v).read_bytes()) for k, v in FILES.items()}


def merge(previous, incoming, key):
    result = {key(r): deepcopy(r) for r in previous}
    for row in incoming:
        result[key(row)] = deepcopy(row)
    return [result[k] for k in sorted(result)]


def compile_data(base, source, approval):
    """Return all questions and in-memory outputs; never writes input/output files."""
    problems = []

    def question(code, locator, message):
        entry = {'code': code, 'locator': locator, 'message': message}
        if entry not in problems:
            problems.append(entry)

    assets = base_assets(base)
    catalog, geometry, types, evidence = (deepcopy(assets[k]) for k in FILES)
    approval = deepcopy(approval)
    if (
        approval.get('format') != 'NTE_DATENFREIGABE'
        or approval.get('format_version') != 1
    ):
        question('FREIGABE', 'Freigabe', 'Datenfreigabe Format Version 1 fehlt.')
    for field in ('patch', 'package_id', 'ruleset_id'):
        if not isinstance(approval.get(field), str) or not approval[field]:
            question('FREIGABE', field, 'Kennung oder Patch fehlt in der Freigabe.')
    if Path(base).suffix == '.zip':
        with zipfile.ZipFile(base) as archive:
            base_raw = archive.read(ASSETS + FILES['catalog'])
    else:
        base_raw = (Path(base) / FILES['catalog']).read_bytes()
    base_hash = digest(base_raw)
    if approval.get('basis', {}).get('katalog_sha256', '').upper() != base_hash:
        question(
            'BASIS_HASH', 'Katalog', 'Der bisherige Katalog passt nicht zur Freigabe.'
        )
    source = Path(source)
    manifest_path = source / 'MANIFEST.tsv'
    try:
        manifest = manifest_path.read_bytes()
        entries = rows(manifest)
    except (OSError, ValueError, UnicodeError) as error:
        question('MANIFEST', 'MANIFEST.tsv', 'Manifest nicht lesbar: ' + str(error))
        return problems, None
    expected_manifest = approval.get('lieferung', {}).get('manifest_sha256', '').upper()
    if digest(manifest) != expected_manifest:
        question(
            'MANIFEST_HASH',
            'MANIFEST.tsv',
            'Prüfsumme des Liefermanifests stimmt nicht.',
        )
    if len(entries) != approval.get('lieferung', {}).get('dateien'):
        question(
            'MANIFEST_COUNT',
            'MANIFEST.tsv',
            'Anzahl der Quelldateien weicht von der Freigabe ab.',
        )
    tables, provenance, source_bytes = {}, [], {}
    seen = set()
    for entry in entries:
        name = entry.get('Name', entry.get('Path', ''))
        p = source / name
        if (
            not name
            or Path(name).is_absolute()
            or not p.resolve().is_relative_to(source.resolve())
            or name in seen
        ):
            question('SOURCE_PATH', name, 'Quellpfad ungültig oder doppelt.')
            continue
        seen.add(name)
        try:
            raw = p.read_bytes()
            if digest(raw) != str(entry.get('SHA256', '')).upper() or len(raw) != int(
                entry['Bytes']
            ):
                question('SOURCE_HASH', name, 'Dateigröße oder Prüfsumme stimmt nicht.')
            source_bytes[name] = raw
            provenance.append({'file': name, 'sha256': digest(raw), 'bytes': len(raw)})
            if name.endswith('.tsv'):
                tables[name] = rows(raw)
        except (OSError, ValueError, UnicodeError, KeyError) as error:
            question('SOURCE', name, 'Quelldatei nicht lesbar: ' + str(error))

    # Optional tables are additions. An absent table never removes existing rows.
    def table(name):
        return tables.get(name + '.tsv', [])

    aliases = {
        **catalog.get('StatAliases', {}),
        **{r['AliasStatID']: r['CanonicalStatID'] for r in table('stat_aliases')},
    }

    def stat(value):
        visited = set()
        while value in aliases:
            if value in visited:
                question('ALIAS', str(value), 'Zyklische Stat-Zuordnung.')
                break
            visited.add(value)
            value = aliases[value]
        return value

    new = approval.get('neue_kennungen', {})
    groups = [
        ('characters', 'Characters', 'CharacterID', 'charaktere'),
        ('arks', 'Arks', 'ArkID', 'arks'),
    ]
    for source_name, target_name, key, permission in groups:
        known = {r[key] for r in catalog[target_name]}
        if permission == 'arks':
            known |= {r['ArkID'] for r in evidence.get('legacy_arks', [])}
        allowed = set(new.get(permission, []))
        for r in table(source_name):
            if r.get(key) not in known | allowed:
                question(
                    'NEW_ID',
                    str(r.get(key)),
                    'Neue Kennung ist nicht freigegeben: ' + permission + '.',
                )
        catalog[target_name] = merge(
            catalog[target_name], table(source_name), lambda r: r[key]
        )
    known_sets = {
        r['SetID']
        for r in evidence.get('legacy_sets', [])
        + evidence.get('current_sets', evidence.get('patch15_sets', []))
    }
    for r in table('sets'):
        if r.get('SetID') not in known_sets | set(new.get('sets', [])):
            question('NEW_ID', str(r.get('SetID')), 'Neues Set ist nicht freigegeben.')
    characters = {r['CharacterID'] for r in catalog['Characters']}
    profiles = {r['BuildProfileID']: r for r in catalog['Profiles']}
    for r in new.get('profile', []):
        ident, character = r.get('id'), r.get('charakter')
        if character not in characters:
            question(
                'PROFILE_CHARACTER',
                str(ident),
                'Profil gehört zu einem unbekannten Charakter.',
            )
        if ident not in profiles:
            profiles[ident] = {
                'BuildProfileID': ident,
                'CharacterID': character,
                'Name': r.get('name'),
                'SourceStatus': 'UNKNOWN',
                'Source': None,
            }
        elif profiles[ident]['CharacterID'] != character:
            question(
                'PROFILE_CHARACTER',
                str(ident),
                'Profil wird einem fremden Charakter zugewiesen.',
            )
    known_stats = (
        set(evidence['stat_units'])
        | {r['CanonicalID'] for r in evidence['registry'] if r['IDType'] == 'STAT'}
        | {r['StatID'] for r in catalog['GuideTargets']}
    )
    known_stats = {stat(v) for v in known_stats} | set(new.get('stats', []))
    units = (
        set(evidence['stat_units'].values())
        | {r.get('Unit') for r in catalog['GuideTargets']}
        | set(approval.get('units', []))
    )
    translations = approval.get('zusatzangaben', {})

    def qualifier_identity(value):
        return ' '.join(
            value.casefold()
            .replace('_', ' ')
            .replace('(', ' ')
            .replace(')', ' ')
            .replace('bonus', ' ')
            .split()
        )

    for r in table('guide_targets'):
        note = r.get('SourceQualifier')
        if note and note not in translations:
            matches = {
                v
                for k, v in translations.items()
                if qualifier_identity(k) == qualifier_identity(note)
            }
            if len(matches) == 1:
                translations[note] = next(iter(matches))
    candidates = {}
    for raw in table('guide_targets'):
        r = {**raw, 'StatID': stat(raw.get('StatID'))}
        profile = profiles.get(r.get('BuildProfileID'))
        locator = str(r.get('BuildProfileID')) + '/' + str(r.get('StatID'))
        if profile is None:
            question(
                'NEW_ID',
                str(r.get('BuildProfileID')),
                'Neues Profil ist nicht freigegeben.',
            )
        elif profile['CharacterID'] != r.get('CharacterID'):
            question(
                'PROFILE_CHARACTER',
                locator,
                'Zielwert gehört zu einem fremden Charakter des Profils.',
            )
        if r.get('StatID') not in known_stats:
            question('STAT', locator, 'Wertkennung ist unbekannt.')
        if r.get('Unit') is not None and r['Unit'] not in units:
            question('UNIT', locator, 'Einheit ist unbekannt.')
        note = r.get('SourceQualifier')
        if note and note not in translations:
            question(
                'QUALIFIER',
                locator,
                'Zusatzangabe benötigt eine freigegebene Erklärung: ' + note,
            )
        for field in ('Minimum', 'RangeUpper', 'ExcludedBonusAmount'):
            if r.get(field) is not None:
                try:
                    if not Decimal(r[field]).is_finite():
                        raise InvalidOperation
                except InvalidOperation, ValueError, TypeError:
                    question(
                        'VALUE',
                        locator + '/' + field,
                        'Zahlenwert ist ungültig; fehlende Werte dürfen leer bleiben.',
                    )
        try:
            at = (
                datetime.fromisoformat(r['RetrievedAtUTC'].replace('Z', '+00:00'))
                if r.get('RetrievedAtUTC')
                else datetime.min.replace(tzinfo=timezone.utc)
            )
            if at.tzinfo is None:
                raise ValueError
        except KeyError, AttributeError, ValueError:
            question(
                'DATE', locator, 'Abrufdatum mit Zeitzone fehlt oder ist ungültig.'
            )
            continue
        candidates.setdefault((r['BuildProfileID'], r['StatID']), []).append((at, r))
    latest = []
    for key, group in sorted(candidates.items()):
        newest = max(at for at, _ in group)
        choices = {encoded(r) for at, r in group if at == newest}
        if len(choices) > 1:
            question(
                'TIE',
                '/'.join(key),
                'Gleich junge Zeilen widersprechen einander; Review muss entscheiden.',
            )
        selected = json.loads(sorted(choices)[0])
        prior = next(
            (
                r
                for r in catalog['GuideTargets']
                if (r['BuildProfileID'], stat(r['StatID'])) == key
            ),
            None,
        )
        if prior and prior.get('RetrievedAtUTC') and selected.get('RetrievedAtUTC'):
            try:
                previous_time = datetime.fromisoformat(
                    prior['RetrievedAtUTC'].replace('Z', '+00:00')
                )
                if previous_time.tzinfo is not None and previous_time > newest:
                    selected = {**prior, 'StatID': stat(prior['StatID'])}
                elif previous_time.tzinfo is not None and previous_time == newest:
                    facts = (
                        'Minimum',
                        'RangeUpper',
                        'Unit',
                        'SourceQualifier',
                        'TargetLevel',
                        'CharacterID',
                        'TargetSetID',
                        'AwakeningChoice',
                        'ArkChoice',
                        'ArkAdvancementChoice',
                    )
                    if any(prior.get(field) != selected.get(field) for field in facts):
                        question(
                            'TIE',
                            str(key),
                            'Bestand und Lieferung enthalten gleich junge widersprüchliche Zielwerte.',
                        )
                        selected = {**prior, 'StatID': stat(prior['StatID'])}
            except ValueError:
                pass  # Unknown historical date is not a new blocking condition.
        latest.append(selected)
    previous_targets = {
        (r['BuildProfileID'], stat(r['StatID'])): {**r, 'StatID': stat(r['StatID'])}
        for r in catalog['GuideTargets']
    }
    targets = merge(
        list(previous_targets.values()),
        latest,
        lambda r: (r['BuildProfileID'], r['StatID']),
    )
    incoming_keys = {(r['BuildProfileID'], r['StatID']) for r in latest}
    for p in profiles.values():
        p['Name'] = approval.get('profilnamen_ersetzen', {}).get(
            p.get('Name'), p.get('Name')
        )
        facts = [r for r in latest if r['BuildProfileID'] == p['BuildProfileID']]
        if facts:
            newest = max(
                facts,
                key=lambda r: (
                    datetime.fromisoformat(r['RetrievedAtUTC'].replace('Z', '+00:00'))
                    if r.get('RetrievedAtUTC')
                    else datetime.min.replace(tzinfo=timezone.utc)
                ),
            )
            p.update(
                SourceStatus=newest.get('DataStatus'),
                GuideSourceID=newest.get('SourceID'),
            )
            if p.get('Source') is None:
                p['Source'] = newest.get('SourceID')
    sources = {r['SourceID']: r for r in table('sources')}
    display_sources = deepcopy(catalog.get('DataPresentation', {}).get('Sources', {}))
    for ident, r in sources.items():
        host = urlparse(r.get('URL') or '').hostname or ''
        display_sources[ident] = {
            'Name': approval.get('source_names', {}).get(ident)
            or (
                'Prydwen'
                if host.removeprefix('www.') == 'prydwen.gg'
                else host.removeprefix('www.') or 'Guide-Quelle'
            ),
            'URL': r.get('URL'),
        }
    qualifiers = deepcopy(catalog.get('DataPresentation', {}).get('Qualifiers', {}))
    qualifiers.update(translations)
    catalog.update(
        Patch=approval.get('patch'),
        PackageID=approval.get('package_id'),
        RulesetID=approval.get('ruleset_id'),
        GuideTargets=targets,
        Profiles=list(profiles.values()),
    )
    catalog['StatAliases'] = aliases
    branch_patch = approval.get('legacy_source_patch') or catalog.get(
        'BranchesSourcePatch'
    )
    if not branch_patch:
        match = re.search(
            r'Stand\s+([0-9]+(?:\.[0-9]+)*)',
            approval.get('entscheidungen', {}).get('leistungszweige', ''),
        )
        branch_patch = match.group(1) if match else None
    catalog['BranchesSourcePatch'] = branch_patch
    catalog['DataPresentation'] = {
        'Sources': display_sources,
        'Qualifiers': qualifiers,
        'LegacyLabel': 'Altbestand bis '
        + str(branch_patch or 'unbekannt')
        + ', für den aktuellen Patch ungeprüft',
        'ExpectedCounts': approval.get('erwartet', {}),
    }
    # Source patch remains a data fact. No target patch is hard-coded into runtime text.
    overrides = deepcopy(
        catalog.get('DataPresentation', {}).get('ArkSummaryOverrides', [])
    )
    for decision_id, decision in assets['catalog'].get('Decisions', {}).items():
        if isinstance(decision, dict) and all(
            k in decision for k in ('arks', 'level', 'base_atk')
        ):
            for ark_id in decision['arks']:
                overrides.append(
                    {
                        'ArkID': ark_id,
                        'Level': decision['level'],
                        'BaseATK': decision['base_atk'],
                        'Authority': decision.get('authority'),
                        'SourceDecision': decision_id,
                    }
                )
    catalog['DataPresentation']['ArkSummaryOverrides'] = merge(
        [], overrides, lambda r: (r['ArkID'], r['Level'])
    )
    catalog['BranchesDataStatus'] = 'UNVERIFIED_FOR_CURRENT_PATCH'
    catalog['DataPresentation']['LegacyStatus'] = next(
        (
            r.get('DataStatus')
            for r in evidence.get('legacy_arks', [])
            if r.get('DataStatus')
        ),
        None,
    )
    for r in catalog['Arks']:
        if r['ArkID'] in approval.get('nicht_mehr_vorab', {}).get('arks', []):
            r['ReleaseStatus'] = 'CURRENT_PER_REVIEW'
            r['OriginalDataStatus'] = r.get('DataStatus')
            r['DataStatus'] = 'HISTORICAL_VALUES_NOT_RECHECKED_FOR_CURRENT_PATCH'
    geometry_rows = []
    for r in table('console_masks'):
        if (
            r.get('CharacterID') not in characters
            or r.get('MaskID') not in geometry['masks']
        ):
            question(
                'CONSOLE',
                str(r.get('CharacterID')),
                'Charakter oder Konsolenmaske ist unbekannt.',
            )
            continue
        geometry_rows.append(
            {
                'character_id': r['CharacterID'],
                'research_id': r.get('ResearchCharacterID'),
                'name': r.get('CharacterName'),
                'mask_id': r['MaskID'],
                'evidence': r,
                'source_file': 'console_masks.tsv',
                'source_sha256': digest(source_bytes['console_masks.tsv']).lower(),
            }
        )
    geometry['characters'] = merge(
        geometry['characters'], geometry_rows, lambda r: r['character_id']
    )
    type_rows = []
    allowed_types = {'Gas', 'Liquid', 'Solid', 'Plasma', 'Condensate', 'Synthesis'}
    for r in table('character_ark_types'):
        if (
            r.get('CharacterID') not in characters
            or r.get('ArkType') not in allowed_types
        ):
            question(
                'ARK_TYPE',
                str(r.get('CharacterID')),
                'Charakter oder Ark-Typ ist unbekannt.',
            )
            continue
        type_rows.append(
            {
                'CharacterID': r['CharacterID'],
                'ResearchCharacterID': r.get('ResearchCharacterID'),
                'CharacterName': r.get('CharacterName'),
                'ArkType': r['ArkType'],
                'QuelleURL': r.get('Source'),
                'AbrufUTC': r.get('RecordedAtUTC'),
                'Patch': r.get('SourcePatch'),
                'Quellenart': 'Guide',
                'Status': r.get('DataStatus'),
                'Hinweis': r.get('Note'),
                'SourceKind': r.get('DataStatus'),
                'SourceEvidence': r.get('Source'),
                'SourceSHA256': digest(source_bytes['character_ark_types.tsv']),
                'IdentityMapping': r.get('IdentityStatus'),
            }
        )
    # Existing rows may represent independent sources, so retain them all.
    for r in type_rows:
        types['Rows'] = [
            old
            for old in types['Rows']
            if not (
                old.get('CharacterID') == r['CharacterID']
                and old.get('SourceEvidence') == r.get('SourceEvidence')
            )
        ] + [r]
    current_arks = merge(
        evidence.get('current_arks', evidence.get('patch15_arks', [])),
        catalog['Arks'],
        lambda r: r['ArkID'],
    )
    current_sets = merge(
        evidence.get('current_sets', evidence.get('patch15_sets', [])),
        table('sets'),
        lambda r: (r['SetID'], r.get('Threshold') or '', r.get('Field') or ''),
    )
    evidence.update(
        current_arks=current_arks, current_sets=current_sets, character_type_rows=types
    )
    registry = {(r['IDType'], r['CanonicalID']): r for r in evidence['registry']}
    for typ, ids in [
        ('CHARACTER', characters),
        ('ARK', {r['ArkID'] for r in current_arks}),
        ('SET', {r['SetID'] for r in current_sets}),
    ]:
        for ident in ids:
            registry.setdefault(
                (typ, ident),
                {
                    'CanonicalID': ident,
                    'IDType': typ,
                    'Status': 'ACTIVE',
                    'Definition': 'Review-approved identity',
                    'SourceArtifact': 'MANIFEST.tsv',
                },
            )
    evidence['registry'] = [registry[k] for k in sorted(registry)]
    counts = {
        'zielwerte': len(targets),
        'profile': len(profiles),
        'charaktere': len(characters),
        'arks_im_paket': len(catalog['Arks']),
        'leistungszweige': len(catalog['Branches']),
        'konsolen': len(geometry['characters']),
        'ark_typ_zeilen': len(types['Rows']),
        'zielwerte_neu': len(incoming_keys - previous_targets.keys()),
        'zielwerte_gleich': sum(
            previous_targets[k].get('Minimum')
            == next(r for r in latest if (r['BuildProfileID'], r['StatID']) == k).get(
                'Minimum'
            )
            for k in incoming_keys & previous_targets.keys()
        ),
        'zielwerte_geaendert': sum(
            previous_targets[k].get('Minimum')
            != next(r for r in latest if (r['BuildProfileID'], r['StatID']) == k).get(
                'Minimum'
            )
            for k in incoming_keys & previous_targets.keys()
        ),
        'profile_ohne_zielwerte': sorted(
            set(profiles) - {r['BuildProfileID'] for r in targets}
        ),
    }
    for key, value in approval.get('erwartet', {}).items():
        if key not in counts or counts[key] != value:
            question(
                'COUNT',
                key,
                'Erwartete Zahl oder Menge weicht ab: erwartet '
                + str(value)
                + ', erhalten '
                + str(counts.get(key))
                + '.',
            )
    payload = {
        'schema_version': '1',
        'patch': approval.get('patch'),
        'package_id': approval.get('package_id'),
        'ruleset_id': approval.get('ruleset_id'),
        'source_manifest_sha256': digest(manifest),
        'provenance': provenance,
        'tables': {
            k: {
                'columns': csv.DictReader(
                    io.StringIO(source_bytes[k].decode('utf-8')), delimiter='\t'
                ).fieldnames,
                'rows': v,
            }
            for k, v in tables.items()
        },
        'decisions': approval.get('entscheidungen', {}),
    }
    catalog['PayloadSHA256'] = digest(encoded(payload))
    evidence['package_payload_sha256'] = catalog['PayloadSHA256'].lower()
    evidence['package_patch'] = catalog['Patch']
    changes = []
    for group, key, prior, after in [
        (
            'Characters',
            'CharacterID',
            assets['catalog']['Characters'],
            catalog['Characters'],
        ),
        ('Arks', 'ArkID', assets['catalog']['Arks'], catalog['Arks']),
        (
            'Profiles',
            'BuildProfileID',
            assets['catalog']['Profiles'],
            catalog['Profiles'],
        ),
        ('GuideTargets', None, assets['catalog']['GuideTargets'], targets),
    ]:
        identity = (
            (lambda r: (r['BuildProfileID'], stat(r['StatID'])))
            if key is None
            else (lambda r, k=key: r[k])
        )
        before = {identity(r): r for r in prior}
        now = {identity(r): r for r in after}
        delivered = (
            {(r['BuildProfileID'], r['StatID']) for r in latest}
            if key is None
            else {
                identity(r)
                for r in table(
                    {'Characters': 'characters', 'Arks': 'arks'}.get(group, 'none')
                )
            }
            if group != 'Profiles'
            else {r.get('id') for r in new.get('profile', [])}
        )
        for ident in sorted(now):
            status = (
                'NEW'
                if ident not in before
                else 'CHANGED'
                if before[ident] != now[ident]
                else 'SAME'
            )
            changes.append(
                {
                    'group': group,
                    'id': ident,
                    'status': status,
                    'in_delivery': ident in delivered,
                    'old': before.get(ident),
                    'new': now[ident],
                }
            )
    result = {
        'catalog': catalog,
        'geometry': geometry,
        'types': types,
        'evidence': evidence,
        'payload': payload,
        'counts': counts,
        'changes': changes,
        'source_bytes': source_bytes,
        'manifest': manifest,
    }
    return sorted(
        problems, key=lambda r: (r['code'], r['locator'], r['message'])
    ), result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('check', 'build'))
    parser.add_argument('--base', required=True, type=Path)
    parser.add_argument('--source', required=True, type=Path)
    parser.add_argument('--approval', required=True, type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--questions', type=Path)
    args = parser.parse_args(argv)
    approval = json.loads(args.approval.read_bytes())
    problems, result = compile_data(args.base, args.source, approval)
    text = ''.join(
        '- ' + r['code'] + ' · ' + r['locator'] + ': ' + r['message'] + '\n'
        for r in problems
    )
    if args.questions:
        if args.questions.exists():
            raise FileExistsError('Fragen-Datei besteht schon; neue Revision verwenden')
        args.questions.parent.mkdir(parents=True, exist_ok=True)
        args.questions.write_text(text, encoding='utf-8', newline='\n')
    if problems:
        print(text, end='')
        return 2
    if args.mode == 'check':
        print('BEREIT')
        return 0
    if args.output is None:
        parser.error('--output fehlt für build')
    args.output.mkdir(parents=True, exist_ok=False)
    for key, name in FILES.items():
        p = args.output / 'assets' / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(encoded(result[key]))
    for key in ('payload', 'counts', 'changes'):
        (args.output / (key + '.json')).write_bytes(encoded(result[key]))
    p = args.output / 'source'
    p.mkdir()
    for name, raw in result['source_bytes'].items():
        target = p / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
    (p / 'MANIFEST.tsv').write_bytes(result['manifest'])
    (args.output / 'approval.json').write_bytes(encoded(approval))
    lines = ['# Datenbericht alt gegen neu\n']
    for r in result['changes']:
        lines += [
            '\n## '
            + r['group']
            + ' '
            + str(r['id'])
            + ' — '
            + r['status']
            + (' / nicht in der Lieferung' if not r['in_delivery'] else '')
            + '\n',
            '\nAlt: ' + json.dumps(r['old'], ensure_ascii=False) + '\n',
            '\nNeu: ' + json.dumps(r['new'], ensure_ascii=False) + '\n',
        ]
    (args.output / 'DATENBERICHT.md').write_text(
        ''.join(lines), encoding='utf-8', newline='\n'
    )
    print(json.dumps({'status': 'BUILT', 'counts': result['counts']}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
