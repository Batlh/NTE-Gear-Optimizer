"""Deterministic synthetic records, identical across the three source trees."""

from pathlib import Path
import json, sys, uuid


def records(catalog, group):
    from nte_gear_optimizer_app.inventory_draft import new_record, fact, stat
    from nte_gear_optimizer_app.inventory_canonical import seal
    from nte_gear_optimizer_app.console_plans import geometry
    from nte_gear_optimizer_app.inventory_codec import validate_record

    shapes = list(geometry()['shapes'])
    result = []
    for i in range(2000 if group == 'C' else 700):
        r = new_record('MODULE', catalog)
        r['id'] = str(uuid.UUID(f'{i + 1:08x}-0000-4000-8000-000000000001'))
        r['updated_utc'] = '2026-01-01T00:00:00+00:00'
        r['sources']['LOCAL_USER']['locator'] = (
            'Synthetic CI fixture, no real ownership or drop evidence'
        )
        shape = 'SHAPE_HORIZONTAL_2' if group == 'A' else shapes[i % len(shapes)]
        kind = geometry()['shapes'][shape]['module_type']
        r['native_shape_id'] = fact(shape)
        r['module_type'] = fact(kind)
        r['rarity'] = fact('S')
        r['enhancement_level'] = fact(20)
        atk, hp = {'II': ('42', '560'), 'III': ('63', '840'), 'IV': ('84', '1120')}[
            kind
        ]
        r['main_stats']['STAT_ATK']['value'] = fact(atk)
        r['main_stats']['STAT_HP']['value'] = fact(hp)
        ids = ['STAT_ATK', 'STAT_HP', 'STAT_CRIT_RATE', 'STAT_CRIT_DMG']
        if group == 'D':
            ids = ['STAT_CYCLE', 'STAT_BREAK', 'STAT_LAKSHANA_DMG', 'STAT_HP']
        for n, key in enumerate(ids, 1):
            from nte_gear_optimizer_app.inventory_codec import evidence

            assert key in evidence()['stat_units'], key
            val = (
                str(1000 + i % 20)
                if group == 'D' and evidence()['stat_units'][key] != 'PERCENT_POINTS'
                else str(1 if group == 'A' else 1 + (i + n) % 4)
            )
            r['substats'][n - 1] = stat(key, value=val, slot=n)
        if group in ('B', 'C', 'D') and i % 7 == 0:
            r['substats'][3] = stat(slot=4)
        r = seal(r)
        validate_record(r, catalog=catalog)
        result.append(r)
    if group != 'A':
        for i in range(0, len(result), 9):
            a = new_record('ASSIGNMENT', catalog)
            a['id'] = str(uuid.UUID(f'{100000 + i:08x}-0000-4000-8000-000000000001'))
            a['updated_utc'] = '2026-01-01T00:00:00+00:00'
            a['item_id'] = result[i]['id']
            a['character_id'] = fact('AKANE')
            a = seal(a)
            validate_record(a, catalog=catalog)
            result.append(a)
    return result


if __name__ == '__main__':
    root = Path(sys.argv[1])
    sys.path.insert(0, str(root / 'src'))
    from nte_gear_optimizer_app.viewmodel import ComparisonViewModel

    out = Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=False)
    catalog = ComparisonViewModel().catalog
    for group in 'ABCD':
        (out / (group + '.json')).write_text(
            json.dumps(
                records(catalog, group),
                ensure_ascii=False,
                sort_keys=True,
                separators=(',', ':'),
            )
            + '\n',
            encoding='utf-8',
            newline='\n',
        )
