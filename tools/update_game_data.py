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

    # Validate each delivered object before any last-row-wins merge. Keep raw
    # source bytes intact: questions and resolved operative rows are separate.
    identities = {
        'characters': 'CharacterID',
        'arks': 'ArkID',
        'sets': 'SetID',
        'character_ark_types': 'CharacterID',
        'console_masks': 'CharacterID',
        'sources': 'SourceID',
        'stat_aliases': 'AliasStatID',
    }
    numeric_fields = {
        'MasterHP',
        'MasterATK',
        'MasterDEF',
        'Level',
        'AscensionStage',
        'BaseATK',
        'SecondaryValue',
        'UsableCellCount',
        'Threshold',
        'Value',
    }

    def row_date(row):
        value = row.get('RetrievedAtUTC') or row.get('RecordedAtUTC')
        if not value:
            return None
        try:
            date = datetime.fromisoformat(value.replace('Z', '+00:00'))
            return date.replace(tzinfo=timezone.utc) if date.tzinfo is None else date
        except ValueError, TypeError:
            return None

    removals = approval.get('entfernte_werte', [])
    if not isinstance(removals, list) or any(
        not isinstance(r, dict)
        or set(r) != {'table', 'id', 'field'}
        or not all(isinstance(v, str) and v for v in r.values())
        for r in removals
    ):
        question(
            'FREIGABE', 'entfernte_werte', 'Liste mit table, id und field erforderlich.'
        )
        removals = []

    def may_clear(table_name, ident, field):
        return {'table': table_name, 'id': str(ident), 'field': field} in removals

    for name, key in identities.items():
        if name + '.tsv' not in tables:
            continue
        delivered = table(name)
        seen_rows = {}
        for row in delivered:
            ident = row.get(key)
            if name == 'sets':
                ident = (ident, row.get('Threshold'), row.get('Field'))
            if not ident:
                question('IDENTITY', name, 'Kennung fehlt.')
            if ident in seen_rows and row != seen_rows[ident]:
                question(
                    'DUPLICATE_CONFLICT',
                    name + '/' + str(ident),
                    'Doppelte Kennung mit unterschiedlichem Inhalt.',
                )
            seen_rows[ident] = row
            for field in numeric_fields & row.keys():
                if row[field] is not None:
                    try:
                        if not Decimal(str(row[field])).is_finite():
                            raise InvalidOperation
                    except InvalidOperation, ValueError:
                        question(
                            'NUMBER',
                            name + '/' + str(ident) + '/' + field,
                            'Zahlenfeld ist keine endliche Zahl.',
                        )
        previous_rows = {
            'sources': [
                {'SourceID': key, 'URL': value.get('URL')}
                for key, value in assets['catalog']
                .get('DataPresentation', {})
                .get('Sources', {})
                .items()
            ],
            'characters': assets['catalog']['Characters'],
            'arks': assets['catalog']['Arks'],
            'sets': assets['evidence'].get(
                'current_sets', assets['evidence'].get('patch15_sets', [])
            ),
            'console_masks': [
                r.get('evidence', {}) for r in assets['geometry']['characters']
            ],
            'character_ark_types': [
                {
                    **r,
                    'RecordedAtUTC': r.get('AbrufUTC'),
                    'Source': r.get('SourceEvidence'),
                }
                for r in assets['types']['Rows']
            ],
            'stat_aliases': [
                {'AliasStatID': k, 'CanonicalStatID': v}
                for k, v in assets['catalog'].get('StatAliases', {}).items()
            ],
        }.get(name, [])

        def identity(row):
            return (
                (row.get(key), row.get('Threshold'), row.get('Field'))
                if name == 'sets'
                else row.get(key)
            )

        prior = {identity(r): r for r in previous_rows}
        value_fields = {
            'sources': ('URL',),
            'characters': (
                'MasterHP',
                'MasterATK',
                'MasterDEF',
                'Level',
                'AscensionStage',
            ),
            'arks': (
                'ArkType',
                'Rarity',
                'BaseATK',
                'SecondaryStatID',
                'SecondaryValue',
                'Unit',
                'Level',
            ),
            'sets': ('Threshold', 'Field', 'Value', 'Unit', 'Condition'),
            'console_masks': ('MaskID', 'BlockedCellsOneBased', 'UsableCellCount'),
            'character_ark_types': ('ArkType',),
            'stat_aliases': ('CanonicalStatID',),
        }.get(name, ())
        resolved = []
        for row in delivered:
            old = prior.get(identity(row))
            if old:
                old_date, new_date = row_date(old), row_date(row)
                different = any(
                    row.get(f) is not None and row.get(f) != old.get(f)
                    for f in value_fields
                )
                if (
                    name == 'sources'
                    and old_date is None
                    and old.get('URL')
                    and row.get('URL')
                    and row['URL'] != old['URL']
                ):
                    question(
                        'SOURCE_HISTORY',
                        str(identity(row)),
                        'Vorhandene Quellenadresse geändert, früheres Datum nicht belegt; Review muss entscheiden.',
                    )
                if old_date and new_date and new_date < old_date:
                    # Retain exactly the incoming schema, not backend helper fields.
                    row = {k: old.get(k, v) for k, v in row.items()}
                elif old_date and new_date and new_date == old_date and different:
                    question(
                        'SAME_AGE_CONFLICT',
                        name + '/' + str(identity(row)),
                        'Gleich alte Quellen widersprechen sich; Freigabe erforderlich.',
                    )
                else:
                    row = {
                        k: old.get(k)
                        if v is None
                        and old.get(k) not in (None, '')
                        and not may_clear(name, row.get(key), k)
                        else v
                        for k, v in row.items()
                    }
            resolved.append(row)
        tables[name + '.tsv'] = resolved
    for row in table('console_masks'):
        mask = geometry['masks'].get(row.get('MaskID'))
        if mask:
            blocked = ';'.join(
                '(' + str(a) + ',' + str(b) + ')' for a, b in mask['blocked']
            )
            check_type = row.get('CountercheckType')
            if (
                row.get('BlockedCellsOneBased') != blocked
                or str(row.get('UsableCellCount')) != str(mask['usable_count'])
                or check_type
                and check_type.isdecimal()
                and row.get('MaskID') != 'CONSOLE_MASK_TYPE_' + check_type
            ):
                question(
                    'CONSOLE_CONFLICT',
                    str(row.get('CharacterID')),
                    'Konsolentyp und gesperrte Felder widersprechen sich.',
                )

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
        if prior:
            for field in ('Minimum', 'RangeUpper', 'ExcludedBonusAmount'):
                if (
                    selected.get(field) is None
                    and prior.get(field) is not None
                    and not may_clear('guide_targets', '/'.join(key), field)
                ):
                    selected[field] = prior[field]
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
    if table('names'):
        name_rows = []
        name_keys = {}
        objects = {
            'ARK': {r['ArkID'] for r in current_arks}
            | {r['ArkID'] for r in evidence.get('legacy_arks', [])},
            'SET': {r['SetID'] for r in current_sets}
            | {r['SetID'] for r in evidence.get('legacy_sets', [])},
            'CHARACTER': characters,
        }
        languages = {'de', 'en', 'fr', 'es', 'ru', 'ja', 'ko', 'zh-Hans', 'zh-Hant'}
        for row in table('names'):
            key = (row.get('ObjectKind'), row.get('ObjectID'), row.get('Language'))
            if key[0] not in objects or key[1] not in objects.get(key[0], set()):
                question(
                    'NAME_OBJECT', str(key), 'Name gehört zu keiner bekannten Kennung.'
                )
            if (
                key[2] not in languages
                or not isinstance(row.get('DisplayName'), str)
                or not row['DisplayName'].strip()
            ):
                question(
                    'NAME_VALUE',
                    str(key),
                    'Sprache oder Spielname fehlt oder ist ungültig.',
                )
            if key in name_keys and name_keys[key] != row.get('DisplayName'):
                question(
                    'NAME_CONFLICT',
                    str(key),
                    'Verschiedene Namen für dieselbe Sprache und Kennung.',
                )
            name_keys[key] = row.get('DisplayName')
            name_rows.append(row)
        catalog['Names'] = merge(
            catalog.get('Names', []),
            name_rows,
            lambda r: (r['ObjectKind'], r['ObjectID'], r['Language']),
        )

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
            tuple(previous_targets[k].get(f) for f in ('Minimum', 'RangeUpper'))
            == tuple(
                next(r for r in latest if (r['BuildProfileID'], r['StatID']) == k).get(
                    f
                )
                for f in ('Minimum', 'RangeUpper')
            )
            for k in incoming_keys & previous_targets.keys()
        ),
        'zielwerte_geaendert': sum(
            tuple(previous_targets[k].get(f) for f in ('Minimum', 'RangeUpper'))
            != tuple(
                next(r for r in latest if (r['BuildProfileID'], r['StatID']) == k).get(
                    f
                )
                for f in ('Minimum', 'RangeUpper')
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
    if approval.get('vorhandene_werte_unveraendert') is True:
        fields = {
            'Characters': (
                'CharacterID',
                ('MasterHP', 'MasterATK', 'MasterDEF', 'Level', 'AscensionStage'),
            ),
            'Arks': (
                'ArkID',
                (
                    'ArkType',
                    'Rarity',
                    'BaseATK',
                    'SecondaryStatID',
                    'SecondaryValue',
                    'Unit',
                    'Level',
                ),
            ),
            'Profiles': ('BuildProfileID', ('CharacterID',)),
        }
        equivalent = True
        for group, (key, values) in fields.items():
            after = {r[key]: r for r in catalog[group]}
            for old in assets['catalog'][group]:
                if old[key] not in after or any(
                    old.get(f) != after[old[key]].get(f) for f in values
                ):
                    equivalent = False
                    question(
                        'EQUIVALENCE',
                        group + '/' + str(old[key]),
                        'Aussage unverändert trifft für vorhandene Werte nicht zu.',
                    )

        def target_key(row):
            return (row['BuildProfileID'], stat(row['StatID']))

        after_targets = {target_key(r): r for r in targets}
        for old in assets['catalog']['GuideTargets']:
            new_target = after_targets.get(target_key(old))
            if new_target is None or any(
                old.get(f) != new_target.get(f)
                for f in ('Minimum', 'RangeUpper', 'Unit', 'ExcludedBonusAmount')
            ):
                equivalent = False
                question(
                    'EQUIVALENCE',
                    str(target_key(old)),
                    'Aussage unverändert trifft für vorhandene Zielwerte nicht zu.',
                )
        old_consoles = {
            r['character_id']: r['mask_id'] for r in assets['geometry']['characters']
        }
        new_consoles = {r['character_id']: r['mask_id'] for r in geometry['characters']}
        if any(new_consoles.get(k) != v for k, v in old_consoles.items()):
            equivalent = False
            question('EQUIVALENCE', 'Konsole', 'Vorhandene Konsolenzuordnung geändert.')

        def require_same(prior_rows, after_rows, key_fn, fields, label):
            nonlocal equivalent
            after_by_id = {key_fn(r): r for r in after_rows}
            for old in prior_rows:
                newer = after_by_id.get(key_fn(old))
                if newer is None or any(old.get(k) != newer.get(k) for k in fields):
                    equivalent = False
                    question(
                        'EQUIVALENCE',
                        label + '/' + str(key_fn(old)),
                        'Vorhandene operative Werte wurden geändert.',
                    )

        require_same(
            assets['evidence'].get(
                'current_sets', assets['evidence'].get('patch15_sets', [])
            ),
            current_sets,
            lambda r: (r['SetID'], r.get('Threshold'), r.get('Field')),
            ('Value', 'Unit', 'Condition'),
            'Sets',
        )
        old_types = {
            (r.get('CharacterID') or r.get('CharacterName'), r.get('ArkType'))
            for r in assets['types']['Rows']
        }
        new_types = {
            (r.get('CharacterID') or r.get('CharacterName'), r.get('ArkType'))
            for r in types['Rows']
        }
        if (
            not old_types <= new_types
            or assets['geometry']['masks'] != geometry['masks']
            or assets['catalog']['Branches'] != catalog['Branches']
        ):
            equivalent = False
            question(
                'EQUIVALENCE',
                'Typen/Masken/Zweige',
                'Vorhandene operative Zuordnungen geändert.',
            )
        for alias, value in assets['catalog'].get('StatAliases', {}).items():
            if aliases.get(alias) != value:
                equivalent = False
                question('EQUIVALENCE', alias, 'Vorhandene Stat-Zuordnung geändert.')
        if equivalent:
            stamps = deepcopy(assets['catalog'].get('EquivalentDataStamps', []))
            stamp = {
                'package_id': assets['catalog']['PackageID'],
                'package_sha256': assets['catalog']['PayloadSHA256'],
            }
            if stamp not in stamps:
                stamps.append(stamp)
            catalog['EquivalentDataStamps'] = stamps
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
    # Exercise the actual pure application loaders in memory: check mode must
    # not create temporary bundles or import any graphical application module.
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
    from nte_gear_optimizer_app.catalog import load_catalog
    from nte_gear_optimizer_app.ark_types import _type_data

    class CatalogBundle:
        def joinpath(self, name):
            if name != 'catalog.json':
                raise FileNotFoundError(name)
            return self

        def read_text(self, *, encoding):
            return encoded(catalog).decode(encoding)

    try:
        loaded = load_catalog(CatalogBundle())
        if loaded != catalog:
            raise ValueError('Katalog nach Laden verändert')
        before_types = _type_data(assets['types'])
        after_types = _type_data(types)
        if after_types is None:
            raise ValueError('Ark-Typ-Datei vom App-Lader abgewiesen')
        before_ids = {
            r.get('CharacterID') or r.get('CharacterName')
            for r in (before_types or {}).get('Rows', [])
        }
        after_ids = {
            r.get('CharacterID') or r.get('CharacterName') for r in after_types['Rows']
        }
        if not before_ids <= after_ids:
            raise ValueError('Bisher verfügbarer Ark-Filter nach Laden ausgefallen')
    except (ValueError, KeyError, TypeError, OSError) as error:
        question('APP_LOADER', 'Paket', str(error))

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
    same = sum(r['status'] == 'SAME' for r in result['changes'])
    lines.append('\nUnveränderte Einträge: ' + str(same) + '\n')
    for r in sorted(
        result['changes'],
        key=lambda row: (row['status'] != 'CHANGED', row['group'], str(row['id'])),
    ):
        if r['status'] == 'SAME':
            continue
        lines.append(
            '\n## ' + r['group'] + ' ' + str(r['id']) + ' — ' + r['status'] + '\n'
        )
        before, after = r['old'] or {}, r['new'] or {}
        for field in sorted(before.keys() | after.keys()):
            if before.get(field) != after.get(field):
                lines.append(
                    '\n'
                    + field
                    + ': '
                    + json.dumps(before.get(field), ensure_ascii=False)
                    + ' → '
                    + json.dumps(after.get(field), ensure_ascii=False)
                    + '\n'
                )
    unused = sorted(
        set(result['source_bytes'])
        - {
            name + '.tsv'
            for name in (
                'characters',
                'arks',
                'sets',
                'character_ark_types',
                'console_masks',
                'sources',
                'stat_aliases',
                'guide_targets',
                'names',
            )
        }
    )
    if unused:
        lines.append('\nNoch nicht verwendet: ' + ', '.join(unused) + '\n')
    (args.output / 'DATENBERICHT.md').write_text(
        ''.join(lines), encoding='utf-8', newline='\n'
    )
    print(json.dumps({'status': 'BUILT', 'counts': result['counts']}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
