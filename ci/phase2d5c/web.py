"""Hosted browsers only: identity anchors, import keyboard path and new action."""

import base64, json, os, sys, traceback
from pathlib import Path

assert os.environ.get('GITHUB_ACTIONS') == 'true'
root = Path.cwd()
sys.path[:0] = [str(root / 'src'), str(root / 'tools'), str(Path(__file__).parent)]
source = root / 'tools/test_web_browser.py'
prefix = source.read_text(encoding='utf-8').split(
    '\ntry:\n    prevent_test_driver_style_injection()', 1
)[0]
sys.argv = [
    str(source),
    'build/web-ci',
    'build/d5c_web',
    'build/native-web-reference.json',
]
ns = {'__file__': str(source), '__name__': '_d5c_web'}
exec(compile(prefix, str(source), 'exec'), ns)
ns['prevent_test_driver_style_injection']()
from fixtures import records
from nte_gear_optimizer_app import (
    comparison_storage as S,
    console_plans as C,
    console_transfer as T,
)
from nte_gear_optimizer_app.inventory_codec import export_chunks
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
from nte_gear_optimizer_app.viewmodel import ComparisonViewModel

out = ns['out']
results = []
anchor_proofs = []
focus_proofs = []
failure = None
catalog = load_extended_catalog()
version = ns['metadata']['app_version']
stamp = S.data_stamp(catalog)


def rpc(page, **msg):
    return page.evaluate('async m=>await window.__nte_rpc(m)', msg)['payload']


def loaded(page):
    page.goto(ns['origin'] + '/')
    ns['ready'](page)
    page.evaluate(r"""async()=>{
      const {ConsolePlanner}=await import('/console.js');
      const trace=window.__d5c_anchor_trace=[];
      const state=()=>{const l=document.getElementById('console-list'),a=document.activeElement;
        return {anchor:l?.virtualAnchor?.(),scrollTop:l?.scrollTop,scrollHeight:l?.scrollHeight,
          clientHeight:l?.clientHeight,focus:{id:a?.id,activeId:a?.dataset.activeId,row:a?.dataset.id}};};
      const add=(name,extra={})=>{if(trace.length<1500)trace.push({name,t:performance.now(),...state(),...extra});};
      for(const name of ['snapshotView','restoreView','render']){
        const original=ConsolePlanner.prototype[name];
        ConsolePlanner.prototype[name]=function(...args){add(name+'_before',{args});
          const value=original.apply(this,args);add(name+'_after',{value:name==='snapshotView'?value:undefined});return value;};
      }
      const original=ConsolePlanner.prototype.virtualRows;
      ConsolePlanner.prototype.virtualRows=function(container,...args){const result=original.call(this,container,...args);
        for(const name of ['virtualRestoreAnchor','virtualFocus']){const fn=container[name];
          container[name]=function(...a){add(name+'_before',{args:a});const v=fn.apply(this,a);
            add(name+'_after');requestAnimationFrame(()=>add(name+'_next_frame'));return v;};}
        return result;};
      for(const event of ['focusin','pointerdown','pointerup','scroll'])
        document.addEventListener(event,e=>{if(e.target.closest?.('#console-list'))add(event,{target:e.target.id,row:e.target.dataset?.id});},true);
    }""")


def stable(page):
    page.wait_for_timeout(120)
    page.evaluate(
        'async()=>{await window.__nte_idle();await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));}'
    )


def anchor(page):
    value = page.locator('#console-list').evaluate("""e=>{
      const top=e.getBoundingClientRect().top+e.clientTop;
      const row=[...e.querySelectorAll('tr.console-module-row')].find(r=>{
        const b=r.getBoundingClientRect();return b.bottom>top+.01&&b.top<top+e.clientHeight;});
      if(!row)throw Error('No actually visible module row');
      return {actual:{id:row.querySelector('button').dataset.id,offset:top-row.getBoundingClientRect().top},reported:e.virtualAnchor()};
    }""")
    assert (
        value['actual']['id'] == value['reported']['id']
        and abs(value['actual']['offset'] - value['reported']['offset']) < 0.1
    ), value
    return value['actual']


def visible_row_tap(page, target, *, touch):
    point = target.evaluate("""e=>{
      const limits=[e.getBoundingClientRect(),document.getElementById('console-list').getBoundingClientRect(),document.getElementById('library-body').getBoundingClientRect()];
      const left=Math.max(0,...limits.map(r=>r.left)),right=Math.min(innerWidth,...limits.map(r=>r.right));
      const top=Math.max(0,...limits.map(r=>r.top)),bottom=Math.min(innerHeight,...limits.map(r=>r.bottom));
      if(right-left<8||bottom-top<8)throw Error('Requested module has no tappable visible intersection');
      return {x:(left+right)/2,y:(top+bottom)/2};
    }""")
    # Locator.click would first scroll the deliberately 2px-clipped row fully
    # into view BEFORE pointerdown. Use a genuine pointer in its visible part.
    if touch:
        page.touchscreen.tap(point['x'], point['y'])
    else:
        page.mouse.click(point['x'], point['y'])


def same_anchor(before, after, context):
    anchor_proofs.append({
        'operation': context, 'before': before, 'after': after,
        'browser': globals().get('browser_name'), 'group': globals().get('group'),
        'row': globals().get('index'), 'width': globals().get('width'),
        'large': globals().get('large'),
    })
    if before['id'] != after['id'] or abs(before['offset'] - after['offset']) > 2:
        (out / 'ANCHOR_FAILURE_TRACE.json').write_text(
            json.dumps(
                {
                    'context': context,
                    'before': before,
                    'after': after,
                    'trace': page.evaluate('window.__d5c_anchor_trace||[]'),
                },
                indent=2,
            )
            + '\n',
            encoding='utf-8',
            newline='\n',
        )
    assert (
        before['id'] == after['id'] and abs(before['offset'] - after['offset']) <= 2
    ), (context, before, after)


def keyboard_result(page, rows, kind, cycle):
    # Invoke the actual file input; navigation thereafter uses real browser keys.
    page.locator('#library').click()
    page.get_by_role(
        'button',
        name=(
            'Inventar importieren' if kind == 'inventory' else 'Vergleiche importieren'
        ),
        exact=True,
    ).click()
    if kind == 'inventory':
        payload = export_chunks(rows[:22], stamp, version)[0]
    else:
        vm = ComparisonViewModel(catalog)
        payload = S.canonical(
            S.envelope(
                [S.make_record(vm, 'Synthetic ' + str(i), stamp) for i in range(22)],
                stamp,
                version,
            )
        )
    page.locator('input[type=file]').set_input_files(
        {'name': 'synthetic.json', 'mimeType': 'application/json', 'buffer': payload}
    )
    listbox = page.locator('.import-outcomes')
    listbox.wait_for()
    stable(page)
    last_key = 'initial'

    def press(key):
        nonlocal last_key
        last_key = key
        page.keyboard.press(key)

    def expect_list(index):
        got = page.evaluate(
            '()=>({isList:document.activeElement?.matches(".import-outcomes > .virtual-list-focus[role=listbox]"),id:document.activeElement?.dataset.activeId})'
        )
        focus_proofs.append({'browser': browser_name, 'kind': kind, 'cycle': cycle, 'key': last_key, 'expected_list_row': index, 'actual': got})
        assert got == {'isList': True, 'id': str(index)}, got

    def expect_close():
        got = page.locator('#close-library').evaluate('e=>e===document.activeElement')
        focus_proofs.append({'browser': browser_name, 'kind': kind, 'cycle': cycle, 'key': last_key, 'expected': 'close-library', 'actual_matches': got})
        assert got is True

    expect_list(0)
    for index in range(1, 4):
        press('ArrowDown')
        expect_list(index)
    press('Tab')
    expect_close()
    press('Shift+Tab')
    expect_list(3)
    press('Shift+Tab')
    expect_close()
    press('Tab')
    expect_list(3)
    press('Enter')
    stable(page)
    assert (
        page.locator('#library-body')
        .get_by_role('button', name='Zurück', exact=True)
        .evaluate('e=>e===document.activeElement')
    )
    press('Enter')
    stable(page)
    expect_list(3)
    for index in range(4, 21):
        press('ArrowDown')
        expect_list(index)
    results.append(
        {'case': 'W02', 'kind': kind, 'cycle': cycle, 'rows': 22, 'status': 'PASS'}
    )
    page.locator('#close-library').click()


try:
    with ns['sync_playwright']() as pw:
        for browser_name in ('chromium', 'webkit'):
            browser = getattr(pw, browser_name).launch()
            context = browser.new_context(
                viewport={'width': 412, 'height': 860}, has_touch=True
            )
            page = context.new_page()
            loaded(page)
            import re
            from nte_gear_optimizer_app.game_names import name_pair

            for language in ('de', 'en'):
                rpc(page, op='store_game_names', language=language)
                for identifier, suffix in [
                    ('ARK_FAR_SIDE_OF_THE_MOON', 'Krit-Schaden 48 %'),
                    ('ARK_CRIME_AND_PUNISHMENT', 'Krit-Rate 24 %'),
                    ('ARK_E8_Q', 'Krit-Rate 24 %'),
                    (
                        next(
                            row['ArkID']
                            for row in catalog['Arks']
                            if row.get('DataStatus') == 'V028_UNVERIFIED_FOR_15'
                        ),
                        'LEGACY',
                    ),
                    (None, 'NO_ARK'),
                ]:
                    page.get_by_role('button', name=re.compile('^Ark:')).click()
                    display = (
                        name_pair(
                            'ARK', identifier, catalog=catalog, language=language
                        )['primary']
                        if identifier is not None
                        else 'nicht angegeben'
                    )
                    page.locator('#search').fill(display)
                    page.locator('#options button').filter(has_text=display).click()
                    stable(page)
                    level = page.locator('input[data-field="ark_level"]')
                    for raw, expected in [
                        ('80', 'Stufe 80: Grund-ANG 570 · ' + suffix),
                        ('1', 'Werte unter Stufe 80 sind unbekannt.'),
                        ('79', 'Werte unter Stufe 80 sind unbekannt.'),
                        ('', 'Stufe nicht angegeben.'),
                        ('80,8', ''),
                        ('81', ''),
                    ]:
                        if suffix == 'LEGACY':
                            expected = 'Grundwerte für Patch 1.6 ungeprüft. Ältere Werte stehen unter „Alte Daten ansehen“.'
                        elif suffix == 'NO_ARK':
                            expected = ''
                        level.fill(raw)
                        ns['until'](
                            page, 'window.__nte_state().ark_level===' + json.dumps(raw)
                        )
                        ns['until'](
                            page,
                            'document.getElementById("ark-values").textContent==='
                            + json.dumps(expected),
                        )
                        assert level.evaluate('e=>e===document.activeElement'), (
                            'Ark text update stole field focus'
                        )
                        if raw in ('80,8', '81'):
                            assert level.locator('..').locator('small').inner_text()
                        results.append(
                            {
                                'case': 'U01',
                                'browser': browser_name,
                                'language': language,
                                'ark': identifier,
                                'level': raw,
                                'status': 'PASS',
                            }
                        )
                    page.screenshot(
                        path=str(out / f'{browser_name}_{language}_{identifier}.png'),
                        full_page=True,
                    )
                # The approved catalog currently has no ATK-only level-80
                # row. Delete just its secondary value in the CI Worker, then
                # exercise the actual selector/input/display path and restore.
                page.evaluate(
                    "async()=>await window.__nte_rpc({op:'d5c_display_fixture',fixture:'missing_secondary'})"
                )
                page.get_by_role('button', name=re.compile('^Ark:')).click()
                display = name_pair(
                    'ARK', 'ARK_E8_Q', catalog=catalog, language=language
                )['primary']
                page.locator('#search').fill(display)
                page.locator('#options button').filter(has_text=display).click()
                stable(page)
                level = page.locator('input[data-field="ark_level"]')
                level.fill('80')
                ns['until'](
                    page,
                    'document.getElementById("ark-values").textContent==="Stufe 80: Grund-ANG 570"',
                )
                assert level.evaluate('e=>e===document.activeElement')
                results.append(
                    {
                        'case': 'U01_ATK_ONLY_DELETED_SECONDARY',
                        'browser': browser_name,
                        'language': language,
                        'status': 'PASS',
                        'invented_values': False,
                    }
                )
                page.evaluate(
                    "async()=>await window.__nte_rpc({op:'d5c_display_fixture',fixture:'restore'})"
                )
            # Old origins stay on named records; only the explicit new action resets the active origin.
            old_catalogs = [
                json.loads(
                    (root / 'data/patch_1_6_r1/base_catalog_2d2.json').read_bytes()
                ),
                json.loads(
                    (
                        root / 'tests/fixtures/data_update_2d5_assets/catalog.json'
                    ).read_bytes()
                ),
                catalog,
            ]
            for i, old_catalog in enumerate(old_catalogs):
                vm = ComparisonViewModel(catalog)
                vm.choose_character('AKANE')
                vm.ark_level = '80'
                old = S.make_record(
                    vm, 'Synthetic origin ' + str(i), S.data_stamp(old_catalog)
                )
                imported = rpc(
                    page,
                    op='store_import',
                    type='comparisons',
                    text=S.canonical(
                        S.envelope([old], old['data_stamp'], version)
                    ).decode(),
                )
                assert imported['counts']['accepted'] == 1, imported
                page.reload()
                ns['ready'](page)
                page.locator('#library').click()
                page.get_by_role(
                    'button', name='Gespeicherte Vergleiche', exact=True
                ).click()
                page.locator('#library-body>section').filter(
                    has_text=old['name']
                ).get_by_role('button', name='Laden', exact=True).click()
                stable(page)
                assert page.evaluate('window.__nte_state().character_id') == 'AKANE'
                before = json.loads(
                    rpc(page, op='store_export', type='comparisons')['files'][0]
                )['records']
                page.locator('#library').click()
                page.get_by_role('button', name='Neuer Vergleich', exact=True).click()
                stable(page)
                assert page.evaluate('window.__nte_state().step') == 0
                assert page.evaluate('window.__nte_state().character_id') is None
                assert not page.evaluate('window.__nte_state().storage.current_foreign')
                after = json.loads(
                    rpc(page, op='store_export', type='comparisons')['files'][0]
                )['records']
                assert after == before
                results.append(
                    {
                        'case': 'D01',
                        'browser': browser_name,
                        'origin': old['data_stamp'],
                        'status': 'PASS',
                    }
                )
            synthetic = records(catalog, 'B')
            for kind in ('inventory', 'comparisons'):
                for cycle in (1, 2):
                    keyboard_result(page, synthetic, kind, cycle)
            context.close()
            for group in 'ABDC':
                context = browser.new_context(
                    viewport={'width': 412, 'height': 860}, has_touch=True
                )
                page = context.new_page()
                loaded(page)
                stock = records(catalog, group)
                for payload in export_chunks(stock, stamp, version):
                    result = rpc(
                        page,
                        op='store_import',
                        type='inventory',
                        payload_b64=base64.b64encode(payload).decode(),
                    )
                    assert not result.get('conflicts'), result
                plan = C.new_plan('AKANE', 'Synthetic anchor')
                rpc(page, op='store_console_import', text=T.encode([plan]).decode())
                page.locator('#library').click()
                page.get_by_role('button', name='Konsole', exact=True).click()
                stable(page)
                if not page.locator('#console-list').count():
                    page.get_by_role('combobox', name='Plan', exact=True).select_option(
                        plan['id']
                    )
                    stable(page)
                for width, height, large in [
                    (412, 860, False),
                    (412, 860, True),
                    (320, 640, False),
                    (320, 640, True),
                    (1280, 800, False),
                    (1280, 800, True),
                ]:
                    page.set_viewport_size({'width': width, 'height': height})
                    page.evaluate(
                        '(v)=>document.documentElement.classList.toggle("font-large",v)',
                        large,
                    )
                    stable(page)
                    for index in [100, 600, 1000] if group == 'C' else [100, 600]:
                        # Initial positioning is setup; every mutation below is a real click.
                        page.locator('#console-list').scroll_into_view_if_needed()
                        data = rpc(page, op='store_console_state')
                        identifier = data['rows'][index]['id']
                        page.locator('#console-list').evaluate(
                            '(e,id)=>e.virtualRestoreAnchor({id,offset:2})', identifier
                        )
                        stable(page)
                        before = anchor(page)
                        target = page.locator(
                            '#console-list button[data-id="' + before['id'] + '"]'
                        )
                        visible_row_tap(page, target, touch=width < 760)
                        stable(page)
                        selected_state = rpc(page, op='store_console_state')
                        assert selected_state['selected'] == before['id'], ('select', selected_state)
                        same_anchor(before, anchor(page), 'select')
                        page.locator('#console-grid button.console-valid').first.click()
                        stable(page)
                        placed_state = rpc(page, op='store_console_state')
                        assert any(p['item_id'] == before['id'] for p in placed_state['placements']), ('place', placed_state)
                        same_anchor(before, anchor(page), 'place')
                        # Select this exact placed module, not an arbitrary
                        # occupied cell or an already selected piece.
                        placed = next(p for p in placed_state['placements'] if p['item_id'] == before['id'])
                        if placed_state['selected'] is not None:
                            page.keyboard.press('Escape')
                            stable(page)
                        cell = ','.join(map(str, placed['cells'][0]))
                        page.locator('#console-grid button[data-cell="' + cell + '"]').click()
                        stable(page)
                        move_state = rpc(page, op='store_console_state')
                        assert move_state['selected'] == before['id'], ('placed select', move_state)
                        same_anchor(before, anchor(page), 'placed select')
                        old_position = [placed['row'], placed['column']]
                        move_cell, destination = next((key, value) for key, value in move_state['tap_places'].items() if value != old_position)
                        page.locator('#console-grid button[data-cell="' + move_cell + '"]').click()
                        stable(page)
                        moved_state = rpc(page, op='store_console_state')
                        moved = next(p for p in moved_state['placements'] if p['item_id'] == before['id'])
                        assert [moved['row'], moved['column']] == destination and destination != old_position, ('move', moved_state)
                        same_anchor(before, anchor(page), 'move')
                        current_state = rpc(page, op='store_console_state')
                        if current_state['selected'] != before['id']:
                            visible_row_tap(page, page.locator('#console-list button[data-id="' + before['id'] + '"]'), touch=width < 760)
                            stable(page)
                        assert rpc(page, op='store_console_state')['selected'] == before['id'], 'Target module must actually be selected before removing'
                        remove = page.get_by_role(
                            'button',
                            name='Gewähltes Modul aus Plan entfernen',
                            exact=True,
                        )
                        remove.click()
                        stable(page)
                        removed_state = rpc(page, op='store_console_state')
                        assert not any(p['item_id'] == before['id'] for p in removed_state['placements']), ('remove', removed_state)
                        same_anchor(before, anchor(page), 'remove')
                        page.set_viewport_size({'width': height, 'height': width})
                        stable(page)
                        same_anchor(before, anchor(page), 'rotation')
                        page.set_viewport_size({'width': width, 'height': height})
                        stable(page)
                        same_anchor(before, anchor(page), 'rotation back')
                        geometry = page.locator(
                            '#console-list button.inventory-card'
                        ).evaluate_all(
                            'es=>es.map(e=>({h:e.clientHeight,s:e.scrollHeight}))'
                        )
                        assert all(v['s'] <= v['h'] + 2 for v in geometry), geometry
                        results.append(
                            {
                                'case': 'W01',
                                'browser': browser_name,
                                'group': group,
                                'row': index,
                                'width': width,
                                'large': large,
                                'anchor': before,
                                'status': 'PASS',
                            }
                        )
                    if group == 'D':
                        page.screenshot(
                            path=str(out / f'{browser_name}_{width}_{large}_D.png'),
                            full_page=True,
                        )
                context.close()
            browser.close()
except Exception:
    failure = traceback.format_exc()
    try:
        (out / 'FAILURE_STATE.json').write_text(json.dumps({
            'state': rpc(page, op='store_console_state'),
            'trace': page.evaluate('window.__d5c_anchor_trace||[]'),
        }, indent=2) + '\n', encoding='utf-8', newline='\n')
    except Exception:
        pass
finally:
    (out / 'RESULT.json').write_text(
        json.dumps(
            {
                'status': 'PASS' if failure is None else 'FAIL',
                'cases': results,
                'anchor_checks': anchor_proofs,
                'focus_checks': focus_proofs,
                'failure': failure,
            },
            indent=2,
        )
        + '\n',
        encoding='utf-8',
        newline='\n',
    )
    (out / 'NETWORK.json').write_text(
        json.dumps(ns['network'], indent=2) + '\n', encoding='utf-8', newline='\n'
    )
    ns['server'].shutdown()
    # Restore the host test driver's observer fix, retaining its before/after proof.
    import hashlib

    fix = json.loads((out / 'PLAYWRIGHT_OBSERVER_FIX.json').read_bytes())
    original = (out / 'PLAYWRIGHT_DRIVER_ORIGINAL.js').read_bytes()
    driver = Path(ns['playwright'].__file__).parent / 'driver/package'
    target = (driver / fix['file']).resolve()
    assert driver.resolve() in target.parents
    assert hashlib.sha256(target.read_bytes()).hexdigest() == fix['sha256_after']
    assert hashlib.sha256(original).hexdigest() == fix['sha256_before']
    target.write_bytes(original)
assert failure is None, failure
