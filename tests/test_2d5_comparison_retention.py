from copy import deepcopy

from nte_gear_optimizer_app import comparison_storage as S
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
from nte_gear_optimizer_app.viewmodel import ComparisonViewModel


def models():
    new = load_extended_catalog()
    old = deepcopy(new)
    old['Characters'] = [r for r in old['Characters'] if r['CharacterID'] != 'NITSA']
    old['Profiles'] = [r for r in old['Profiles'] if r['CharacterID'] != 'NITSA']
    future = ComparisonViewModel(new)
    future.choose_character('NITSA')
    known = ComparisonViewModel(old)
    known.choose_character('ADLER')
    return new, old, future, known


def test_held_name_does_not_collide_across_three_versions(tmp_path):
    new, old, future, known = models()
    store = S.ComparisonStore(tmp_path, new, 'new')
    original = store.save_named(future, 'Mein Vergleich')
    for i in range(3):
        older = S.ComparisonStore(tmp_path, old, 'old').load()
        saved = older.save_named(
            known, 'Mein Vergleich' if i == 0 else 'Zusatz ' + str(i)
        )
        if i == 0:
            assert saved['name'] == 'Mein Vergleich (2)'
        restored = S.ComparisonStore(tmp_path, new, 'new').load()
        assert any(
            r['id'] == original['id'] and r['state'] == original['state']
            for r in restored.records
        )
        restored.save()


def test_autosave_survives_three_version_roundtrips(tmp_path):
    new, old, future, known = models()
    store = S.ComparisonStore(tmp_path, new, 'new')
    for i in range(3):
        future.current['ScaleDirect'] = str(100 + i)
        store.save_current(future, edited=True)
        older = S.ComparisonStore(tmp_path, old, 'old').load()
        older.save_current(known, edited=True)
        store = S.ComparisonStore(tmp_path, new, 'new').load()
        assert store.current['state']['character_id'] == 'ADLER'
        assert any(r['state']['character_id'] == 'NITSA' for r in store.records)


def test_duplicate_existing_names_are_renamed_on_load(tmp_path):
    new, _, future, known = models()
    first = S.make_record(future, 'Gleich', S.data_stamp(new))
    second = S.make_record(known, 'Gleich', S.data_stamp(new))
    store = S.ComparisonStore(tmp_path, new, 'test')
    store.path.write_bytes(
        S.canonical(S.envelope([first, second], S.data_stamp(new), 'test'))
    )
    store.load()
    assert [r['name'] for r in store.records] == ['Gleich', 'Gleich (2)']
    assert store.records[0]['state'] == first['state']
    assert store.records[1]['state'] == second['state']
    store.save()
    assert len(S.ComparisonStore(tmp_path, new, 'test').load().records) == 2


def test_rename_and_import_reserve_inactive_names(tmp_path):
    new, old, future, known = models()
    initial = S.ComparisonStore(tmp_path, new, 'new')
    initial.save_named(future, 'Reserviert')
    older = S.ComparisonStore(tmp_path, old, 'old').load()
    active = older.save_named(known, 'Anderer Name')
    older.rename(active['id'], 'Reserviert')
    assert older.records[0]['name'] == 'Reserviert (2)'
    incoming = S.make_record(known, 'Reserviert', S.data_stamp(old))
    result = older.import_file(
        S.canonical(S.envelope([incoming], S.data_stamp(old), 'old'))
    )
    assert result['records'][0]['name'] == 'Reserviert (3)'
    restored = S.ComparisonStore(tmp_path, new, 'new').load()
    assert len(restored.records) == 3
    assert len({r['name'] for r in restored.records}) == 3


def test_equivalent_comparison_import_keeps_original_stamp(tmp_path):
    new, _, future, _ = models()
    old_stamp = {'package_id': 'SYNTHETIC_OLD', 'package_sha256': 'A' * 64}
    new['EquivalentDataStamps'] = [old_stamp]
    record = S.make_record(future, 'Gleichwertig', old_stamp)
    payload = S.canonical(S.envelope([record], old_stamp, 'test'))
    result = S.import_records(payload, new)
    assert not result['notices']
    assert result['records'][0]['data_stamp'] == old_stamp
    store = S.ComparisonStore(tmp_path, new, 'test')
    store.path.write_bytes(payload)
    store.load()
    assert not any('anderer Datenstand' in n for n in store.notices)
    assert store.records[0]['data_stamp'] == old_stamp
