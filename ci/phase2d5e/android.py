"""Hosted emulator only: released pointers, visible cards, actual Python GC APIs."""

from pathlib import Path
import hashlib, json, os, subprocess, sys, time, traceback, shlex

assert os.environ.get('GITHUB_ACTIONS') == 'true'
SCOPE = os.environ.get('NTE_D5E_ANDROID_SCOPE', 'all')
assert SCOPE in ('all', 'console-and-held-gc', 'held-gc-only')
if os.environ.get('GITHUB_EVENT_PATH'):
    event = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_bytes())
    if (
        (event.get('head_commit') or {})
        .get('message', '')
        .startswith('Phase 2D-5e final:')
    ):
        assert SCOPE == 'all', 'Final Android evidence must be complete'
sys.path[:0] = ['src', 'tests', 'tools']
source = Path('tools/d1_console_android.py')
raw = source.read_text(encoding='utf-8').split('\ntry:\n')[0]
raw = raw.replace('build/d1_console_android', 'build/d5e_android')
ns = {'__file__': str(source.resolve()), '__name__': '_d5e_android_helpers'}
exec(compile(raw, str(source), 'exec'), ns)
(
    ui,
    PKG,
    ACTIVITY,
    wait,
    action,
    settings,
    tap,
    launch,
    capture,
    cell,
    drag,
    visible_point,
) = [
    ns[k]
    for k in (
        'ui',
        'PKG',
        'ACTIVITY',
        'wait',
        'action',
        'settings',
        'tap',
        'launch',
        'capture',
        'cell',
        'drag',
        'visible_list_point',
    )
]
from nte_gear_optimizer_app import console_plans as C
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.inventory_cards import card_parts
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
from test_d5c_card_reuse import stock, uncached

checks = []
failure = None
catalog = load_extended_catalog()
records = stock(catalog, 'B')


def intent(*args):
    ui.adb('shell', 'am', 'start', '--activity-single-top', '-n', ACTIVITY, *args)


def oracle(name):
    s = ui.fresh()
    con = s['console']
    draw = s['console_drawn']
    rows = C.module_rows(con['plan'], records, (), None, None)
    entries, cards = uncached(rows, catalog, records, (), con['plan'], con['selected'])
    expected = {identifier: text for text, identifier in entries}
    for row in con['rows']:
        assert row['name'] == expected[row['id']], (name, row['id'], 'row text')
    for row in draw['rows']:
        assert row['parts'] == card_parts(cards[row['id']]), (
            name,
            row['id'],
            'drawn text',
        )
    if name.startswith('CLEARED'):
        assert draw['footer'].startswith('Geleert') and not con['plan']['placements']
    checks.append(
        {
            'test': 'E01_' + name,
            'status': 'PASS',
            'visible_card_count': len(draw['rows']),
            'row_count': len(rows),
            'footer': draw['footer'],
        }
    )
    capture(name)


def place_one(by_drag=False):
    s = ui.fresh()
    plan = s['console']['plan']
    choices = [
        (r, C.possible_places(plan, r['id'], r['native_shape_id']['value']))
        for r in records
        if r['record_type'] == 'MODULE'
        and r['id'] not in {p['item_id'] for p in plan['placements']}
    ]
    choices = [(r, p) for r, p in choices if p]
    if not choices:
        return False
    # Prefer the currently visible fitting row, then scroll through real events.
    visible = {r['id'] for r in s['console']['rows']}
    order = {r['record']['id']: i for i, r in enumerate(C.module_rows(plan, records))}
    attached = [order[key] for key in visible if key in order]
    assert attached
    center = sum(attached) / len(attached)
    nearest = min(choices, key=lambda pair: abs(order[pair[0]['id']] - center))
    row, places = next(((r, p) for r, p in choices if r['id'] in visible), nearest)
    ident = row['id']
    start, s = visible_point(ident, positions=order)
    assert len(start) == 2 and all(isinstance(v, (int, float)) for v in start)
    shape = row['native_shape_id']['value']
    anchor = places[0]
    if by_drag:
        # A list drag previews above the finger by its shape height + 48dp.
        target = list(cell(s, *anchor))
        unit = s['console']['board'][2] / 5
        density = s['inventory']['metrics']['density']
        height = max(r for r, c in C.geometry()['shapes'][shape]['cells'])
        offset = height * unit + 48 * density - unit / 2
        target[1] += round(
            offset * s['native_surface']['screen_rect'][3] / s['window'][1]
        )
        drag(start, tuple(target))
    else:
        ui.adb('shell', 'input', 'tap', *map(str, start))
        s = wait(lambda q: q['console']['selected'] == ident, 'Physical row selection')
        ui.adb(
            'shell',
            'input',
            'tap',
            *map(str, cell(s, *min(C.occupied(shape, *anchor)))),
        )
    wait(
        lambda q: any(
            p['item_id'] == ident for p in q['console']['plan']['placements']
        ),
        'Released pointer did not place module',
    )
    return True


def clear():
    s = ui.fresh()
    tap(s['console']['plan_actions'], s, 'Plan actions')
    action('Alles leeren')
    action('Leeren bestätigen')
    wait(
        lambda q: q.get('console') and not q['console']['plan']['placements'],
        'Clear after confirmation',
    )


def labels(name):
    s = ui.fresh()
    bad = [
        x
        for x in s['page_labels']
        if x['opacity'] <= 0 or x['height'] <= 0 or min(x['texture']) <= 0
    ]
    assert not bad, (name, bad)
    checks.append({'test': 'E04_' + name, 'status': 'PASS', 'labels': s['page_labels']})
    capture(name)


def check_trial_pair(pair):
    keys = (
        'enabled',
        'mode',
        'pause_owned',
        'freeze_owned',
        'deferred_gestures',
        'idle_collections',
        'freeze_calls',
    )
    for trial in pair:
        assert trial['scope_trace_complete'] is True, 'Missing completed GC scope trace'
        assert trial['scope_api_real'] is True, 'GC scope trace is not a real API delegate'
        assert all(
            event.get('real_builtin') is True and event.get('module') == 'gc'
            for event in trial['scope_api_events']
        ), 'Non-real GC mutator observation'
        reads = trial['scope_api_reads']
        assert reads and all(
            r['real_builtin'] is True and r['module'] == 'gc' for r in reads
        ), 'Missing real GC getter witness'
        required = {'get_threshold', 'isenabled'} if trial['optimized'] else {'get_threshold'}
        if trial['optimized'] and trial['before']['enabled'] and trial['before']['threshold'][0]:
            required.add('get_freeze_count')
        assert required <= {r['operation'] for r in reads}, 'Incomplete GC getter witness'
    for phase in ('during', 'after'):
        assert {k: pair[0][phase][k] for k in keys} == {
            k: pair[1][phase][k] for k in keys
        }, (phase, pair)
        for trial in pair:
            if phase == 'during' and trial['optimized'] and trial['scope_entered']['owned']:
                assert trial['before']['mode'] == 'BASE'
                assert trial[phase]['threshold'] == [0, *trial['before']['threshold'][1:]], (
                    'Owned collection deferral threshold differs', phase, trial
                )
            else:
                assert trial[phase]['threshold'] == trial['before']['threshold'], (
                    'GC threshold was not preserved or restored', phase, trial
                )
            # Foreign ownership must remain untouched. Count changes from
            # refcounting in two fresh processes are observations, not causal
            # evidence of this scope's actions. Require the exact real API
            # mutation trace as well as policy state and positive frozen stock.
            if trial['before']['mode'] != 'BASE' or trial['before']['frozen_objects']:
                assert trial['scope_api_events'] == [], (
                    'Scope mutated foreign GC state', trial
                )
                assert trial['scope_entered'] == {'owned': False, 'promoted': False}
                assert trial['scope_after'] == {'owned': False, 'promoted': False}
            if trial['before']['frozen_objects']:
                assert trial[phase]['frozen_objects'] > 0, (
                    'Foreign frozen population disappeared', phase, trial
                )
    release_keys = (
        'mode',
        'automatic_gc_paused',
        'automatic_gc_enabled',
        'freeze_owned',
        'deferred_gestures',
        'idle_collections',
        'freeze_calls',
    )
    assert {k: pair[0]['after_touch_release'][k] for k in release_keys} == {
        k: pair[1]['after_touch_release'][k] for k in release_keys
    }, ('Post-UP state differs', pair)
    return True


try:
    ns['ns']['prepare_locale']()
    subprocess.run([sys.executable, 'tools/a10_install_emulator.py'], check=True)
    s = launch()
    directory = s['console_data_dir']
    assert (
        directory.startswith(('/data/', '/storage/'))
        and PKG in directory
        and '..' not in directory
    )
    ui.adb('shell', 'am', 'force-stop', PKG)
    data = ui.out / 'synthetic_app_data'
    data.mkdir()
    InventoryStore(data, catalog, 'SYNTHETIC').commit(records=records)
    C.ConsolePlanStore(data).put(C.new_plan('AKANE', 'Synthetic console'))
    for p in data.rglob('*'):
        if p.is_file():
            target = directory + '/' + p.relative_to(data).as_posix()
            ui.adb('shell', 'run-as', PKG, 'mkdir', '-p', str(Path(target).parent))
            subprocess.run(
                [
                    'adb',
                    'exec-in',
                    'run-as',
                    PKG,
                    'sh',
                    '-c',
                    'cat > ' + shlex.quote(target),
                ],
                input=p.read_bytes(),
                check=True,
            )
    launch()
    if SCOPE == 'all':
        labels('empty')
        ui.choose('Charakter', 'AKANE')
        labels('character')
        s = ui.fresh()
        if s['ark_filter']['toggle_rect']:
            tap(s['ark_filter']['toggle_rect'], s, 'All Arks')
        # Fixed catalog source, no game-rule inference; mismatch is only a warning.
        from nte_gear_optimizer_app.ark_types import (
            load_character_ark_types,
            character_type,
            selection_warning,
        )

        expected = character_type('AKANE', load_character_ark_types(), 'Akane')
        wanted = next(
            a['ArkID']
            for a in catalog['Arks']
            if selection_warning(catalog['Arks'], a['ArkID'], expected)
        )
        ui.choose('Ark', 'ARK_E8_Q')
        labels('ark_without_level')
        key = 'level:ArkLevel'
        rect, s = ui.reach(
            lambda s: s['inputs'][key]['rect'], lambda s: s['page_scroll']
        )
        ui.tap(rect, s)
        wait(lambda s: s['inputs'][key]['focus'], 'Actual level editor focused')
        ui.adb('shell', 'input', 'text', '80')
        s = wait(lambda s: s['inputs'][key]['text'] == '80', 'Actual Android text80')
        from nte_gear_optimizer_app.ark_values_display import ark_values

        expected_text = ark_values(catalog, 'ARK_E8_Q', '80')
        assert expected_text and any(
            x['text'] == expected_text for x in s['page_labels']
        )
        labels('ark_level80')
        ui.adb('shell', 'input', 'keyevent', '4')
        ui.choose('Ark', wanted)
        labels('mismatch')
        counts = []
        for i in range(20):
            ui.choose('Charakter', None if i % 2 == 0 else 'AKANE')
            s = ui.fresh()
            counts.append(s['ark_values_bindings'])
            labels('character_switch_' + str(i))
        assert len(set(counts)) == 1, counts
        ui.choose('Ark', None)
        labels('remove_ark')
        ui.choose('Charakter', None)
        labels('remove_character')
        from nte_gear_optimizer_app import texts as T

        ui.choose(T.UI['type'], 'DAMAGE')
        ui.choose(T.UI['scale'], 'ANG')
        for step in (1, 2, 3):
            s = ui.fresh()
            tap(s['next'], s, 'Next')
            wait(lambda s: s['step'] == step, 'Actual step button')
            labels('step_' + str(step))
        for step in (2, 1, 0):
            s = ui.fresh()
            tap(s['back'], s, 'Previous')
            wait(lambda s: s['step'] == step, 'Actual back button')
            labels('back_' + str(step))
        settings()
        action('Inventar')
        wait(
            lambda s: s['inventory']['record_count'] == len(records),
            'Synthetic inventory ready',
            90,
        )
        intent('--ez', 'nte_ci_inventory_gc_check', 'true')
        s = wait(
            lambda q: q['performance_probe'].get('inventory_gc_check') is not None,
            'Actual Android GC contract result',
            90,
        )
        result = s['performance_probe']['inventory_gc_check']
        assert result['status'] == 'PASS', result
        assert result['python_version'].startswith('3.14.2'), result['python_version']
        checks.append(
            {'test': 'E03_ANDROID_02_03_04_07', 'status': 'PASS', 'result': result}
        )
    else:
        settings()
        action('Inventar')
        wait(
            lambda s: s['inventory']['record_count'] == len(records),
            'Tail inventory ready',
            90,
        )
    if SCOPE != 'held-gc-only':
        action('Konsole planen')
        wait(lambda s: s.get('console') and s['console']['rows'], 'Console ready')
        place_one()
        clear()
        oracle('CLEARED_ONE')
        s = ui.fresh()
        tap(s['console']['plan_actions'], s, 'Plan actions')
        action('Zurück zum Inventar')
        action('Konsole planen')
        wait(
            lambda s: s.get('console') and s['console']['rows'],
            'Console reentry after one',
        )
        oracle('REENTER_AFTER_ONE')
        for _ in range(10):
            if not place_one(by_drag=True):
                break
        s = ui.fresh()
        assert s['console']['plan']['placements'], 'No physical drag placement'
        assert not any(
            C.possible_places(
                s['console']['plan'], r['id'], r['native_shape_id']['value']
            )
            for r in records
            if r['record_type'] == 'MODULE'
            and r['id']
            not in {p['item_id'] for p in s['console']['plan']['placements']}
        ), 'Drag fixture stopped before no-fit'
        clear()
        oracle('CLEARED_DRAG')
        s = ui.fresh()
        tap(s['console']['plan_actions'], s, 'Plan actions')
        action('Zurück zum Inventar')
        action('Konsole planen')
        wait(lambda s: s.get('console') and s['console']['rows'], 'Console reentry')
        oracle('REENTER')
        ui.adb('shell', 'input', 'keyevent', '4')
        wait(lambda s: not s.get('console'), 'Back from console')
        checks.append({'test': 'ANDROID_START_BACK', 'status': 'PASS'})
    # Real held Android DOWN during bounded checked-page scope. Artificial hold
    # is intentionally excluded from every performance measurement.
    trials = []
    for mode in ('BASE', 'FREEZE', 'DEFER', 'BOTH'):
        pair = []
        for optimized in (False, True):
            ui.adb('shell', 'am', 'force-stop', PKG)
            launch()
            intent('--es', 'nte_ci_gc_mode', mode)
            wait(
                lambda s: s['performance_probe']['gc_policy']['mode'] == mode,
                'GC trial mode',
            )
            intent('--ez', 'nte_ci_gc_trial', 'true' if optimized else 'false')
            wait(
                lambda s: s['performance_probe'].get('gc_load_trial', {}).get('armed'),
                'GC trial arm',
            )
            settings()
            action('Inventar')
            s = wait(
                lambda s: (
                    s['performance_probe'].get('gc_load_trial', {}).get('waiting')
                ),
                'Checked-page scope waiting',
            )
            sx, sy, sw, sh = ui.screen_rect(s['page_scroll'], s)
            x, y = round(sx + sw * 0.95), round(sy + sh * 0.5)
            ui.adb(
                'shell', 'input', 'motionevent', 'DOWN', str(round(x)), str(round(y))
            )
            try:
                contact = wait(
                    lambda s: (
                        s['performance_probe']['active_contacts'] > 0
                        and s['performance_probe']
                        .get('gc_load_trial', {})
                        .get('waiting')
                    ),
                    'App acknowledged held DOWN while checked-page scope is active',
                )
                intent('--ez', 'nte_ci_gc_trial_release', 'true')
                s = wait(
                    lambda s: (
                        s['performance_probe'].get('gc_load_trial', {}).get('after')
                        is not None
                        and s['performance_probe'].get('gc_load_trial', {}).get('scope_trace_complete') is True
                    ),
                    'Checked-page scope restored',
                )
                trial = s['performance_probe']['gc_load_trial']
                assert trial['released']
                trial['touch_acknowledged_before_release'] = {
                    'active_contacts': contact['performance_probe']['active_contacts'],
                    'waiting': contact['performance_probe']['gc_load_trial']['waiting'],
                }
            finally:
                intent('--ez', 'nte_ci_gc_trial_release', 'true')
                ui.adb(
                    'shell', 'input', 'motionevent', 'UP', str(round(x)), str(round(y))
                )
            loaded = wait(
                lambda s: s['inventory']['record_count'] == len(records),
                'Load during pointer finished',
            )
            settled = wait(
                lambda s: (
                    s['performance_probe']['active_contacts'] == 0
                    and not s['performance_probe']['gc_policy']['automatic_gc_paused']
                    and s['performance_probe']['gc_policy']['automatic_gc_enabled']
                ),
                'UP acknowledged and automatic GC restored by its owner',
            )
            trial['after_touch_release'] = settled['performance_probe']['gc_policy']
            assert trial['before']['threshold'] == trial['after']['threshold']
            assert trial['before']['freeze_owned'] == trial['after']['freeze_owned']
            if not trial['before']['freeze_owned']:
                assert trial['after']['frozen_objects'] == 0
            else:
                assert trial['after']['frozen_objects'] > 0
            pair.append(trial)
            (ui.out / 'GC_TRIAL_PROGRESS.json').write_text(
                json.dumps(
                    {'mode': mode, 'pair': pair, 'completed_modes': trials}, indent=2
                )
                + '\n',
                encoding='utf-8',
                newline='\n',
            )
        check_trial_pair(pair)
        trials.append(
            {
                'mode': mode,
                'baseline_without_acceleration': pair[0],
                'optimized': pair[1],
            }
        )
    checks.append(
        {
            'test': 'E03_04_REAL_ANDROID_DOWN_IN_CHECKED_SCOPE',
            'status': 'PASS',
            'trials': trials,
        }
    )
except Exception:
    failure = traceback.format_exc()
finally:
    (ui.out / 'RESULT.json').write_text(
        json.dumps(
            {
                'status': 'FAIL' if failure else 'PASS',
                'scope': SCOPE,
                'scope_is_complete': SCOPE == 'all',
                'failure': failure,
                'checks': checks,
                'test_sha256': hashlib.sha256(Path(__file__).read_bytes())
                .hexdigest()
                .upper(),
            },
            indent=2,
        )
        + '\n',
        encoding='utf-8',
        newline='\n',
    )
    try:
        (ui.out / 'LAST_STATE.json').write_text(
            json.dumps(ui.state(), indent=2) + '\n', encoding='utf-8', newline='\n'
        )
    except Exception:
        pass
    try:
        (ui.out / 'app.log').write_text(ui.app_logs(), encoding='utf-8', newline='\n')
    except Exception:
        pass
assert failure is None, failure
