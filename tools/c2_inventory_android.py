"""CI-only actual Android touches, restart and native inventory file dialogs."""

import json, os, subprocess, sys, time, traceback, uuid
from pathlib import Path

assert os.environ.get('GITHUB_ACTIONS') == 'true'
source = Path(__file__).with_name('c1_storage_android.py')
prefix = source.read_text(encoding='utf-8').split('\ntry:\n')[0]
prefix = prefix.replace('build/c1_storage_android', 'build/c2_inventory_android')
ns = {'__file__': str(source), '__name__': '_c2_existing_android_helpers'}
exec(compile(prefix, str(source), 'exec'), ns)
ui, PKG, ACTIVITY, wait, action, settings, tap, document, launch = [
    ns[k]
    for k in (
        'ui',
        'PKG',
        'ACTIVITY',
        'wait',
        'action',
        'settings',
        'tap',
        'document',
        'launch',
    )
]
checks, targets = ns['checks'], ns['targets']
failure = None


def launch():
    ui.adb(
        'shell',
        'am',
        'start',
        '-n',
        ACTIVITY,
        '--ez',
        'nte_ci_test',
        'true',
        '--ez',
        'nte_a3_cause',
        'true',
        '--ez',
        'nte_ci_frame_profiling',
        'true',
    )
    return wait(lambda s: 'persistence' in s, 'App storage probe did not start', 90)


def inventory():
    settings()
    action('Inventar')
    return wait(
        lambda s: s['inventory']['loaded'] and bool(s.get('debug')),
        'Inventory menu not loaded',
        120,
    )


def cancel_layers():
    for _ in range(8):
        s = ui.fresh()
        if s.get('modal'):
            tap(s['modal']['cancel'], s, 'Abbrechen')
        elif s.get('debug'):
            ui.adb('shell', 'input', 'keyevent', '4')
        else:
            return s
    raise AssertionError('Modal layers did not close')


def numeric(prefix, text):
    action(prefix)
    s = wait(
        lambda s: s['inventory']['form_input'] is not None, 'Inventory field missing'
    )
    tap(s['inventory']['form_input']['rect'], s, prefix)
    wait(lambda s: s['inventory']['form_input']['focus'], 'Inventory field not focused')
    ui.adb('shell', 'input', 'text', text)
    wait(
        lambda s: s['inventory']['form_input']['text'] == text,
        'Native inventory text not synchronized',
    )
    ui.adb('shell', 'input', 'keyevent', '4')
    action('Übernehmen')


def select_id(identifier):
    s = wait(lambda s: s.get('modal') is not None, 'Inventory selector missing')
    rect, s = ui.reach(
        lambda s: next(r['rect'] for r in s['modal']['rows'] if r['id'] == identifier),
        lambda s: s['modal']['scroll'],
    )
    tap(rect, s, 'Stück wählen')
    return ui.fresh()


def import_path(path):
    subprocess.run(
        ['adb', 'push', str(path), '/sdcard/Download/' + path.name], check=True
    )
    ui.adb(
        'shell',
        'am',
        'broadcast',
        '-a',
        'android.intent.action.MEDIA_SCANNER_SCAN_FILE',
        '-d',
        'file:///sdcard/Download/' + path.name,
    )
    inventory()
    action('Inventar importieren')
    assert document(path.name), (
        'SAF navigation did not select inventory file; XML evidence retained'
    )


try:
    assert ui.adb('get-serialno').strip().startswith('emulator-')
    ns['prepare_locale']()
    subprocess.run([sys.executable, 'tools/a10_install_emulator.py'], check=True)
    ui.adb('logcat', '-c')
    launch()
    inventory()
    action('Module')
    action('Neues Stück')
    numeric('Hauptwert ANG', '84')
    numeric('Verstärkungsstufe', '0')
    action('Stück speichern')
    s = wait(
        lambda s: s['inventory']['record_count'] == 1, 'Inventory piece was not saved'
    )
    original = s['inventory']['records'][0]
    assert original['main_stats']['STAT_ATK']['value']['value'] == '84'
    identifier = original['id']
    checks.append(
        {
            'name': 'ANDROID_CREATE_PIECE_NATIVE_INPUT',
            'status': 'PASS',
            'id': identifier,
        }
    )
    cancel_layers()
    ui.adb('shell', 'am', 'force-stop', PKG)
    launch()
    s = inventory()
    assert s['inventory']['records'][0]['id'] == identifier
    assert (
        s['inventory']['records'][0]['main_stats']['STAT_ATK']['value']['value'] == '84'
    )
    checks.append(
        {
            'name': 'ANDROID_RESTART_PIECE_PRESENT',
            'status': 'PASS',
            'load_ms': s['inventory']['load_ms'],
        }
    )
    action('Inventar exportieren')
    action('Alles exportieren')
    action('Export bestätigen')
    action('In Downloads speichern')
    time.sleep(2)
    paths = [
        v.strip()
        for v in ui.adb(
            'shell',
            'find',
            '/sdcard/Download',
            '-maxdepth',
            '1',
            '-name',
            'NTE_Inventar_*.json',
        ).splitlines()
        if v.strip()
    ]
    assert len(paths) == 1, paths
    exported = ui.out / 'exported.json'
    subprocess.run(['adb', 'pull', paths[0], str(exported)], check=True)
    doc = json.loads(exported.read_text(encoding='utf-8'))
    assert (
        doc['content_type'] == 'NTE_INVENTORY' and doc['records'][0]['id'] == identifier
    )
    checks.append({'name': 'ANDROID_NATIVE_INVENTORY_EXPORT', 'status': 'PASS'})
    doc['records'][0]['main_stats']['STAT_ATK']['value']['value'] = '85'
    changed = ui.out / 'NTE_C2_changed.json'
    changed.write_text(
        json.dumps(doc, ensure_ascii=False), encoding='utf-8', newline='\n'
    )
    import_path(changed)
    wait(
        lambda s: (
            s.get('debug') and any('eigene Kopie' in k for k in s['debug']['buttons'])
        ),
        'Per-piece conflict question missing',
    )
    action('Als eigene Kopie übernehmen')
    s = wait(
        lambda s: s['inventory']['record_count'] == 2, 'Conflict copy not saved', 120
    )
    copied = next(r for r in s['inventory']['records'] if r['id'] != identifier)
    assert (
        copied['modified']
        and copied['main_stats']['STAT_ATK']['value']['value'] == '85'
    )
    checks.append(
        {
            'name': 'ANDROID_IMPORT_EXPLICIT_CONFLICT_COPY',
            'status': 'PASS',
            'id': copied['id'],
        }
    )
    cancel_layers()
    inventory()
    action('Module')
    action('Aktive Stücke')
    select_id(identifier)
    action('Archivieren')
    s = wait(lambda s: identifier in s['inventory']['archived'], 'Piece not archived')
    checks.append({'name': 'ANDROID_ARCHIVE_NO_DELETE', 'status': 'PASS'})
    cancel_layers()
    ui.choose('Charakter', 'ADLER')
    ui.choose('Leistungstyp', 'DAMAGE')
    ui.choose('Skalierung', 'ANG')
    s = ui.fresh()
    tap(s['next'], s, 'Weiter')
    rect, s = ui.reach(
        lambda s: s['inputs']['current:ScaleDirect']['rect'], lambda s: s['page_scroll']
    )
    tap(rect, s, 'Aktuelle Gesamtwerte')
    wait(
        lambda s: s['inputs']['current:ScaleDirect']['focus'],
        'Current field not focused',
    )
    # A tap initiates IME binding asynchronously. Send exactly one text event
    # only after the actual current manager/service window state is ready.
    from android_ime_state import read_ime_state

    deadline = time.monotonic() + 20
    while True:
        manager = ui.adb('shell', 'dumpsys', 'input_method')
        try:
            shown = read_ime_state(manager)['shown']
        except ValueError:
            shown = False
        if shown:
            break
        assert time.monotonic() < deadline, 'Current field IME not ready'
        time.sleep(0.1)
    (ui.out / 'current_total_ime_before.txt').write_text(
        manager, encoding='utf-8', newline='\n'
    )
    ui.adb('shell', 'input', 'text', '2560')
    s = wait(
        lambda s: s['inputs']['current:ScaleDirect']['text'] == '2560',
        'Single OS text event not visible',
    )
    (ui.out / 'current_total_after_input.json').write_text(
        json.dumps(s, ensure_ascii=False), encoding='utf-8', newline='\n'
    )
    ui.adb('shell', 'input', 'keyevent', '4')
    wait(
        lambda s: s['comparison_inputs']['current'].get('ScaleDirect') == '2560',
        'Current total input missing',
    )
    s = ui.fresh()
    tap(s['next'], s, 'Weiter')
    for slot in ('x', 'y'):
        s = ui.fresh()
        totals = dict(s['comparison_inputs']['current'])
        rect, s = ui.reach(
            lambda s: s['inventory']['take_buttons'][slot], lambda s: s['page_scroll']
        )
        tap(rect, s, 'Aus Inventar ' + slot)
        action('Modul wählen')
        select_id(copied['id'])
        action('Teilwerte übernehmen')
        s = wait(
            lambda s: (
                s['persistence']['current']
                and slot in s['persistence']['current'].get('inventory_refs', {})
            ),
            'Snapshot not persisted',
        )
        assert s['comparison_inputs']['current'] == totals
        assert (
            s['comparison_inputs'][{'x': 'before', 'y': 'after'}[slot]]['ScaleDirect']
            == '85'
        )
        checks.append(
            {
                'name': 'ANDROID_TAKE_' + slot.upper() + '_TOTALS_UNCHANGED',
                'status': 'PASS',
            }
        )
    # A separate synthetic import exercises real 2000-record loading/list UI.
    cancel_layers()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
    from copy import deepcopy
    from nte_gear_optimizer_app.comparison_storage import seal, canonical

    doc['records'] = []
    for i in range(2000):
        row = deepcopy(original)
        row['id'] = f'00000000-0000-4000-8000-{i:012d}'
        row['sources'] = {
            k: {**v, 'kind': 'SYNTHETIC', 'status': 'CI_PERFORMANCE_NOT_OWNED_DATA'}
            for k, v in row['sources'].items()
        }
        doc['records'].append(seal(row))
    bulk = ui.out / 'NTE_C2_2000_SYNTHETIC.json'
    bulk.write_bytes(canonical(doc))
    import_path(bulk)
    s = wait(
        lambda s: (
            s['inventory']['record_count'] == 2002
            and s['persistence']['writes_in_flight'] == 0
            and (s.get('modal') or {}).get('title')
            == 'Inventar-Import – Ergebnis je Stück'
        ),
        '2000-record import not completed',
        180,
    )
    checks.append({'name': 'ANDROID_2000_DURABLE_IMPORT', 'status': 'PASS'})
    cancel_layers()
    ui.adb('shell', 'am', 'force-stop', PKG)
    launch()
    # Restored X/Y references start inventory loading during app.on_start.
    # Observe that real cold load before asking the user-facing menu to open.
    s = wait(
        lambda s: s['inventory']['loaded'] and not s['inventory']['loading'],
        '2000-record restart load not completed',
        180,
    )
    assert s['inventory']['record_count'] == 2002
    assert identifier in s['inventory']['archived']
    assert s['comparison_inputs']['current']['ScaleDirect'] == '2560'
    assert s['comparison_inputs']['before']['ScaleDirect'] == '85'
    assert s['comparison_inputs']['after']['ScaleDirect'] == '85'
    checks.append(
        {
            'name': 'ANDROID_2000_RESTART_LOAD',
            'status': 'PASS',
            'load_ms': s['inventory']['load_ms'],
            'records': 2002,
        }
    )
    inventory()
    action('Module')
    action('Aktive Stücke')
    s = wait(lambda s: s.get('modal') is not None, 'Large inventory list missing')
    assert '2001' in s['modal']['title']
    s = wait(
        lambda s: s['inventory']['selector_warmup']['last']['status'] == 'PREPARED',
        'Inventory GL preparation missing',
        20,
    )
    assert s['inventory']['selector_warmup']['last']['outside_gesture']
    assert s['inventory']['selector_warmup']['last']['textures'] > 0
    assert 0 < len([r for r in s['modal']['rows'] if r['rect'] is not None]) < 50, (
        'Inventory list not virtualized'
    )
    pool_before = dict(s['inventory']['pool_stats'])
    measured = []
    post_gesture_snapshots = []
    for reverse in (False, False, True):
        before_y = s['modal']['scroll_y']
        prior = {g['touch_id'] for g in s['performance_probe']['gestures']}
        ui.swipe(s['modal']['scroll'], s, reverse=reverse)
        # Serialization is intentionally deferred during a gesture. An old idle
        # snapshot is not proof that this OS gesture has finished.
        nonce = uuid.uuid4().hex
        ui.adb(
            'shell',
            'am',
            'start',
            '--activity-single-top',
            '-n',
            ACTIVITY,
            '--es',
            'nte_ci_idle_snapshot_nonce',
            nonce,
        )
        s = wait(
            lambda s: (
                s['performance_probe'].get('idle_snapshot_nonce') == nonce
                and not s['performance_probe']['scroll_active']
                and s['performance_probe']['active_contacts'] == 0
            ),
            'Scroll did not settle',
            30,
        )
        assert s['modal']['scroll_y'] != before_y, (
            'Native gesture did not move inventory list'
        )
        new = [
            g for g in s['performance_probe']['gestures'] if g['touch_id'] not in prior
        ]
        assert new, 'No new native gesture evidence'
        post_gesture_snapshots.append(
            {
                'nonce': nonce,
                'scroll_before': before_y,
                'scroll_after': s['modal']['scroll_y'],
                'new_touch_ids': [g['touch_id'] for g in new],
            }
        )
        measured.extend(new)
    assert s['inventory']['pool_stats']['constructed'] == pool_before['constructed']
    assert (
        s['inventory']['pool_stats']['geometry_updates']
        == pool_before['geometry_updates']
    )
    (ui.out / 'POST_GESTURE_SNAPSHOTS.json').write_text(
        json.dumps(post_gesture_snapshots, indent=2) + '\n',
        encoding='utf-8',
        newline='\n',
    )
    gestures = measured
    assert gestures, 'No native scroll timing evidence'
    (ui.out / 'inventory_2000_performance.json').write_text(
        json.dumps(
            {
                'display': s['performance_probe']['display'],
                'pool_before': pool_before,
                'pool_after': s['inventory']['pool_stats'],
                'list_first_visible_ms': s['inventory']['list_visible_ms'],
                'gestures': gestures,
                'note': 'CI AVD timing; Samsung native refresh target requires device counterprobe.',
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding='utf-8',
        newline='\n',
    )
    checks.append(
        {
            'name': 'ANDROID_2000_REAL_IMPORT_VIRTUAL_NATIVE_SCROLL',
            'status': 'PASS',
            'rows': len([r for r in s['modal']['rows'] if r['rect'] is not None]),
            'device_refresh_goal': 'UNVERIFIED_AVD_IS_NOT_SAMSUNG',
        }
    )
except Exception:
    failure = traceback.format_exc()
    try:
        (ui.out / 'failure_probe.json').write_text(
            json.dumps(ui.state(), ensure_ascii=False), encoding='utf-8', newline='\n'
        )
        (ui.out / 'failure_input_method.txt').write_text(
            ui.adb('shell', 'dumpsys', 'input_method'), encoding='utf-8', newline='\n'
        )
    except Exception:
        (ui.out / 'failure_diagnostic_error.txt').write_text(
            traceback.format_exc(), encoding='utf-8', newline='\n'
        )
finally:
    result = {
        'status': 'FAIL' if failure else 'PASS',
        'failure': failure,
        'checks': checks,
        'targets': targets,
    }
    (ui.out / 'result.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8', newline='\n'
    )
    log = subprocess.run(
        ['adb', 'logcat', '-d'],
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace',
    )
    (ui.out / 'logcat.txt').write_text(
        log.stdout + log.stderr, encoding='utf-8', newline='\n'
    )
    subprocess.run(
        ['adb', 'exec-out', 'screencap', '-p'],
        stdout=(ui.out / 'final.png').open('wb'),
        check=False,
    )
assert failure is None, failure
