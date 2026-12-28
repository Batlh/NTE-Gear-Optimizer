"""Read exact historical points for warnings only; never supply input values."""

from decimal import Decimal


def known(value):
    return (
        value.get('value')
        if isinstance(value, dict) and value.get('state') == 'KNOWN'
        else None
    )


def reference_hints(record, catalog):
    legacy = catalog.get('LegacyReference', {})
    result = []

    def mismatch(path, actual, expected, row):
        if (
            actual is not None
            and expected not in (None, '')
            and Decimal(actual) != Decimal(expected)
        ):
            result.append(
                {
                    'code': 'INV-V08',
                    'path': path,
                    'message': 'SOURCE_VALUE_MISMATCH_UNVERIFIED: Eingabe '
                    + actual
                    + '; Tabellenwert '
                    + expected
                    + ' – '
                    + catalog.get('DataPresentation', {}).get(
                        'LegacyLabel', 'Altbestand, für den aktuellen Patch ungeprüft'
                    ),
                    'source_record': row.get('RecordID'),
                    'source_sha256': row.get('SourceSHA256'),
                    'original_patch': row['Original'].get('PatchSnapshot')
                    or row['Original'].get('Patch'),
                }
            )

    kind = record['record_type']
    if kind == 'MODULE':
        rarity, typ, level = (
            known(record[k]) for k in ('rarity', 'module_type', 'enhancement_level')
        )
        for row in legacy.get('ModuleEndpoints', []):
            v = row['Original']
            if (
                v.get('ModuleRarity'),
                v.get('ModuleType'),
                int(v['EnhancementLevel']),
            ) == (rarity, typ, level):
                for stat, key in [('STAT_ATK', 'FlatATK'), ('STAT_HP', 'FlatHP')]:
                    mismatch(
                        '$.main_stats.' + stat + '.value',
                        known(record['main_stats'][stat]['value']),
                        v.get(key),
                        row,
                    )
    elif kind == 'CARTRIDGE':
        rarity, level = known(record['rarity']), known(record['enhancement_level'])
        stat = known(record['main_stat']['stat_id'])
        for row in legacy.get('CartridgeLevels', []):
            v = row['Original']
            if (v.get('Rarity'), v.get('StatID'), int(v['ItemLevel'])) == (
                rarity,
                stat,
                level,
            ):
                mismatch(
                    '$.main_stat.value',
                    known(record['main_stat']['value']),
                    v.get('Value'),
                    row,
                )
    elif kind == 'ARK':
        ark, level, stage = (
            known(record['ark_id']),
            known(record['level']),
            known(record['ascension_stage']),
        )
        rows = [
            row
            for row in legacy.get('ArkExactPoints', [])
            if (
                row['Original'].get('CanonicalArkID'),
                row['Original'].get('Level'),
                row['Original'].get('ArkAscensionStage'),
            )
            == (ark, str(level), str(stage))
        ]
        if not rows:
            result.append(
                {
                    'code': 'INV-A04',
                    'path': '$.level',
                    'message': 'Kein exakt belegter Ark-Punkt für diese Stufe/Sterne; keine Interpolation, Eingaben bleiben erhalten',
                }
            )
        for row in rows:
            for field, key in [
                ('main_stat', 'MainStatValue'),
                ('secondary_stat', 'SecondaryValue'),
            ]:
                idkey = 'MainStatID' if field == 'main_stat' else 'SecondaryStatID'
                if known(record[field]['stat_id']) == row['Original'].get(idkey):
                    mismatch(
                        '$.' + field + '.value',
                        known(record[field]['value']),
                        row['Original'].get(key),
                        row,
                    )
    return result
