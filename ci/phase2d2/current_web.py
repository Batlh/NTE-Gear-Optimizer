"""CI-only current console: real Worker, pointer, persistence and privacy paths."""

from pathlib import Path
import os, sys, json, traceback, copy, importlib.util

assert os.environ.get('GITHUB_ACTIONS') == 'true'
root = Path.cwd()
sys.path.insert(0, str(root / 'tools'))
sys.path.insert(0, str(root / 'tests'))
source = root / 'tools/test_web_browser.py'
raw = source.read_text(encoding='utf-8')
prefix = raw.split('\ntry:\n    prevent_test_driver_style_injection()', 1)[0]
assert prefix != raw
sys.argv = [
    str(source),
    'build/web-ci',
    'build/d2_current_web',
    'build/native-web-reference.json',
]
ns = {'__file__': str(source), '__name__': '_d2_current_web'}
exec(compile(prefix, str(source), 'exec'), ns)
from nte_gear_optimizer_app import console_plans as C
from nte_gear_optimizer_app.console_transfer import encode
from console_worker_parity import run as native_parity

expected = native_parity()
observations = []
failure = None
try:
    ns['prevent_test_driver_style_injection']()
    with ns['sync_playwright']() as pw:
        for browser_name in ['chromium', 'webkit']:
            browser = getattr(pw, browser_name).launch()
            context = browser.new_context(
                has_touch=True, viewport={'width': 412, 'height': 860}
            )
            errors = []
            ns['listen'](context, browser_name + ' console', errors)
            page = context.new_page()
            page.goto(ns['origin'] + '/')
            ns['ready'](page)
            actual = json.loads(
                page.evaluate(
                    "async()=>await window.__nte_rpc({op:'console_tap_parity'})"
                )
            )
            assert actual == expected
            observations.append(
                {
                    'browser': browser_name,
                    'case': '13700_worker_taps',
                    'result': 'PASS',
                    'parity': actual,
                }
            )

            from console_transfer_worker_parity import run as transfer_native

            native_cases = transfer_native()
            worker_cases = json.loads(
                page.evaluate(
                    "async()=>await window.__nte_rpc({op:'console_transfer_parity'})"
                )
            )
            assert worker_cases == native_cases
            observations.append(
                {
                    'browser': browser_name,
                    'case': 'native_worker_transfer_table',
                    'result': 'PASS',
                    'cases': worker_cases,
                }
            )

            def rpc(op, **extra):
                return page.evaluate(
                    'async message=>await window.__nte_rpc(message)',
                    {'op': op, **extra},
                )

            def console():
                return rpc('store_console_state')['payload']

            inv = (ns['fixtures'] / 'one.json').read_text(encoding='utf-8')
            rpc('store_import', type='inventory', text=inv)
            rpc('store_console_new')
            rpc('store_console_character', id='AKANE')
            rpc('store_console_mask', id='CONSOLE_MASK_TYPE_2')
            page.locator('#library').click()
            page.get_by_role('button', name='Konsole', exact=True).click()
            page.locator('#console-grid').wait_for()
            data = console()
            assert data['rows']
            chosen = data['rows'][0]['id']
            page.locator('#console-list button').first.click()
            data = console()
            assert data['selected'] == chosen
            page.locator('#console-list button').first.click()
            page.evaluate('async()=>await window.__nte_idle()')
            assert console()['selected'] is None
            page.locator('#console-list button').first.click()
            page.evaluate('async()=>await window.__nte_idle()')
            data = console()
            assert data['tap_places'], {
                'selected': data['selected'],
                'rows': len(data['rows']),
                'anchors': len(data['anchors']),
            }
            cell, anchor = next(iter(data['tap_places'].items()))
            page.locator('[data-cell="' + cell + '"]').click()
            page.wait_for_timeout(600)
            assert len(console()['plan']['placements']) == 1
            observations.append(
                {
                    'browser': browser_name,
                    'case': 'real_pointer_tap_place',
                    'result': 'PASS',
                }
            )
            # Select a placed module, move it with actual mouse pointer events.
            before = console()
            p = before['plan']['placements'][0]
            page.locator(
                '[data-cell="' + str(p['row']) + ',' + str(p['column']) + '"]'
            ).scroll_into_view_if_needed()
            start = page.locator(
                '[data-cell="' + str(p['row']) + ',' + str(p['column']) + '"]'
            ).bounding_box()
            page.mouse.move(
                start['x'] + start['width'] / 2, start['y'] + start['height'] / 2
            )
            page.mouse.down()
            page.wait_for_timeout(400)
            selected = console()
            anchors = selected['anchors']
            target = next((a for a in anchors if a != [p['row'], p['column']]), None)
            assert target
            target_box = page.locator(
                '[data-cell="' + str(target[0]) + ',' + str(target[1]) + '"]'
            ).bounding_box()
            page.mouse.move(
                target_box['x'] + target_box['width'] / 2,
                target_box['y'] + target_box['height'] / 2,
                steps=12,
            )
            page.mouse.up()
            page.wait_for_timeout(600)
            assert [
                console()['plan']['placements'][0][k] for k in ['row', 'column']
            ] == target
            observations.append(
                {
                    'browser': browser_name,
                    'case': 'mouse_drag_no_jump',
                    'result': 'PASS',
                }
            )
            # Escape cancels a real in-progress drag; no UP until after Escape.
            p = console()['plan']['placements'][0]
            box = page.locator(
                '[data-cell="' + str(p['row']) + ',' + str(p['column']) + '"]'
            ).bounding_box()
            before = console()['plan']
            page.mouse.move(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)
            page.mouse.down()
            page.wait_for_timeout(250)
            page.mouse.move(
                box['x'] + box['width'] + 20, box['y'] + box['height'] + 20, steps=5
            )
            page.keyboard.press('Escape')
            page.mouse.up()
            assert console()['plan'] == before
            observations.append(
                {'browser': browser_name, 'case': 'escape_cancel', 'result': 'PASS'}
            )
            if browser_name == 'chromium':
                session = context.new_cdp_session(page)
                p = console()['plan']['placements'][0]
                box = page.locator(
                    '[data-cell="' + str(p['row']) + ',' + str(p['column']) + '"]'
                ).bounding_box()
                x = box['x'] + box['width'] / 2
                y = box['y'] + box['height'] / 2
                before = console()['plan']
                session.send(
                    'Input.dispatchTouchEvent',
                    {'type': 'touchStart', 'touchPoints': [{'x': x, 'y': y, 'id': 1}]},
                )
                page.wait_for_timeout(300)
                session.send(
                    'Input.dispatchTouchEvent',
                    {
                        'type': 'touchMove',
                        'touchPoints': [{'x': x + 70, 'y': y + 60, 'id': 1}],
                    },
                )
                session.send(
                    'Input.dispatchTouchEvent',
                    {'type': 'touchCancel', 'touchPoints': []},
                )
                assert console()['plan'] == before
                observations.append(
                    {
                        'browser': browser_name,
                        'case': 'real_touch_cancel',
                        'result': 'PASS',
                    }
                )
            else:
                observations.append(
                    {
                        'browser': browser_name,
                        'case': 'real_touch_cancel',
                        'result': 'OPEN',
                        'reason': 'Playwright WebKit exposes tap but no native moving touch cancellation API; not replaced by synthetic event PASS.',
                    }
                )
            if browser_name == 'chromium':
                # Genuine moving touch commit, plus a second simultaneous finger.
                p = console()['plan']['placements'][0]
                cell = page.locator(
                    '[data-cell="' + str(p['row']) + ',' + str(p['column']) + '"]'
                )
                cell.scroll_into_view_if_needed()
                box = cell.bounding_box()
                x, y = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2
                session.send(
                    'Input.dispatchTouchEvent',
                    {'type': 'touchStart', 'touchPoints': [{'x': x, 'y': y, 'id': 1}]},
                )
                page.wait_for_timeout(300)
                active = console()
                target = next(
                    a for a in active['anchors'] if a != [p['row'], p['column']]
                )
                b = page.locator(
                    '[data-cell="' + str(target[0]) + ',' + str(target[1]) + '"]'
                ).bounding_box()
                tx, ty = b['x'] + b['width'] / 2, b['y'] + b['height'] / 2
                for n in range(1, 11):
                    session.send(
                        'Input.dispatchTouchEvent',
                        {
                            'type': 'touchMove',
                            'touchPoints': [
                                {
                                    'x': x + (tx - x) * n / 10,
                                    'y': y + (ty - y) * n / 10,
                                    'id': 1,
                                }
                            ],
                        },
                    )
                session.send(
                    'Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []}
                )
                page.evaluate('async()=>await window.__nte_idle()')
                assert [
                    console()['plan']['placements'][0][k] for k in ['row', 'column']
                ] == target
                observations.append(
                    {
                        'browser': browser_name,
                        'case': 'native_moving_touch_commit',
                        'result': 'PASS',
                    }
                )
                p = console()['plan']['placements'][0]
                cell = page.locator(
                    '[data-cell="' + str(p['row']) + ',' + str(p['column']) + '"]'
                )
                cell.scroll_into_view_if_needed()
                box = cell.bounding_box()
                x, y = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2
                before = console()['plan']
                session.send(
                    'Input.dispatchTouchEvent',
                    {'type': 'touchStart', 'touchPoints': [{'x': x, 'y': y, 'id': 1}]},
                )
                page.wait_for_timeout(300)
                session.send(
                    'Input.dispatchTouchEvent',
                    {
                        'type': 'touchMove',
                        'touchPoints': [{'x': x + 40, 'y': y + 40, 'id': 1}],
                    },
                )
                session.send(
                    'Input.dispatchTouchEvent',
                    {
                        'type': 'touchStart',
                        'touchPoints': [
                            {'x': x + 40, 'y': y + 40, 'id': 1},
                            {'x': x + 90, 'y': y + 90, 'id': 2},
                        ],
                    },
                )
                session.send(
                    'Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []}
                )
                page.evaluate('async()=>await window.__nte_idle()')
                assert console()['plan'] == before
                observations.append(
                    {
                        'browser': browser_name,
                        'case': 'native_second_finger_cancel',
                        'result': 'PASS',
                    }
                )
            else:
                observations.append(
                    {
                        'browser': browser_name,
                        'case': 'native_moving_touch_commit_and_second_finger',
                        'result': 'OPEN',
                        'reason': 'Playwright WebKit exposes tap but no moving multi-touch injection API',
                    }
                )

            # Keyboard selection -> movement -> placement -> removal. Existing
            # fixture setup is separate; all actions below are native key events.
            rpc('store_console_clear', confirmed=True)
            page.get_by_role('button', name='Zur Übersicht', exact=True).click()
            page.get_by_role('button', name='Konsole', exact=True).click()

            def focus_with_tab(selector):
                for _ in range(90):
                    page.keyboard.press('Tab')
                    if page.locator(selector).first.evaluate(
                        '(el)=>el===document.activeElement'
                    ):
                        return
                raise AssertionError('Keyboard cannot reach ' + selector)

            # 2D-4 contract explicitly permits one tab stop plus arrow navigation.
            focus_with_tab('#console-list')
            page.keyboard.press('Home')
            page.keyboard.press('Enter')
            page.evaluate('async()=>await window.__nte_idle()')
            data = console()
            assert data['selected'] and data['tap_places']
            cell, anchor = next(iter(data['tap_places'].items()))
            r, c = map(int, cell.split(','))
            focus_with_tab('#console-grid button')
            for _ in range(r - 1):
                page.keyboard.press('ArrowDown')
            for _ in range(c - 1):
                page.keyboard.press('ArrowRight')
            page.keyboard.press('Enter')
            page.evaluate('async()=>await window.__nte_idle()')
            assert len(console()['plan']['placements']) == 1
            focus_with_tab('#console-grid button')
            for _ in range(r - 1):
                page.keyboard.press('ArrowDown')
            for _ in range(c - 1):
                page.keyboard.press('ArrowRight')
            page.keyboard.press('Delete')
            page.evaluate('async()=>await window.__nte_idle()')
            assert console()['plan']['placements'] == []
            observations.append(
                {
                    'browser': browser_name,
                    'case': 'native_keyboard_select_place_remove',
                    'result': 'PASS',
                }
            )

            for mode in ['normal', 'font-large', 'zoom-double']:
                page.evaluate(
                    "mode=>{document.documentElement.classList.remove('font-large','zoom-double');if(mode!=='normal')document.documentElement.classList.add(mode);}",
                    mode,
                )
                for width in [320, 412, 900, 1280]:
                    page.set_viewport_size({'width': width, 'height': 860})
                    try:
                        ns['audit'](page)
                        # Top-layer clipping is not reflected in document.scrollWidth.
                        # Every console control must fit horizontally, including
                        # controls vertically outside the current scroll position.
                        geometry = page.evaluate(
                            """()=>{
                              const dialog=document.getElementById('library-dialog');
                              const body=document.getElementById('library-body');
                              const d=dialog.getBoundingClientRect();
                              const b=body.getBoundingClientRect();
                              const bounds={left:Math.max(0,b.left),right:Math.min(innerWidth,b.right)};
                              const controls=[...body.querySelectorAll('button,select')]
                                .filter(e=>e.getClientRects().length)
                                .map(e=>({label:e.getAttribute('aria-label')||e.textContent,
                                  rect:e.getBoundingClientRect().toJSON()}));
                              return {dialog:d.toJSON(),close:document.getElementById('close-library').getBoundingClientRect().toJSON(),innerWidth,innerHeight,bounds,
                                bodyOverflow:body.scrollWidth>body.clientWidth+1,
                                clipped:controls.filter(e=>e.rect.left<bounds.left-1||e.rect.right>bounds.right+1)};
                            }"""
                        )
                        assert geometry['dialog']['left'] >= -1, geometry
                        assert geometry['dialog']['right'] <= width + 1, geometry
                        assert geometry['dialog']['top'] >= -1, geometry
                        assert (
                            geometry['dialog']['bottom'] <= geometry['innerHeight'] + 1
                        ), geometry
                        assert (
                            geometry['close']['top']
                            >= max(0, geometry['dialog']['top']) - 1
                        ), geometry
                        assert (
                            geometry['close']['bottom']
                            <= min(
                                geometry['innerHeight'], geometry['dialog']['bottom']
                            )
                            + 1
                        ), geometry
                        assert geometry['close']['height'] >= 44, geometry
                        assert page.locator('#import-progress').is_hidden()
                        assert page.locator('#import-status').inner_text() == ''
                        assert not geometry['bodyOverflow'], geometry
                        assert not geometry['clipped'], geometry
                    except AssertionError:
                        observations.append(
                            {
                                'browser': browser_name,
                                'case': 'responsive_failure',
                                'mode': mode,
                                'width': width,
                                'metrics': page.evaluate(
                                    "()=>({innerWidth,zoom:getComputedStyle(document.documentElement).zoom,dialog:document.getElementById('library-dialog').getBoundingClientRect().toJSON(),grid:document.getElementById('console-grid').getBoundingClientRect().toJSON(),cells:[...document.querySelectorAll('#console-grid button')].map(e=>e.getBoundingClientRect().toJSON())})"
                                ),
                            }
                        )
                        page.screenshot(
                            path=str(
                                ns['out'] / f'{browser_name}_{width}_{mode}_FAIL.png'
                            )
                        )
                        raise
                    page.locator('#library-body').evaluate('(node)=>node.scrollTop=0')
                    page.screenshot(
                        path=str(ns['out'] / f'{browser_name}_{width}_{mode}.png')
                    )
                observations.append(
                    {
                        'browser': browser_name,
                        'case': 'responsive_' + mode,
                        'result': 'PASS',
                        'widths': [320, 412, 900, 1280],
                        'zoom_scope': 'Native CSS zoom 2, not merely a larger screenshot'
                        if mode == 'zoom-double'
                        else mode,
                    }
                )
            page.evaluate(
                "()=>document.documentElement.classList.remove('font-large','zoom-double')"
            )
            # Shared native-format bytes and private debug contents.
            native_plan = C.new_plan('CHAR_AKANE_RIN', 'PRIVATE_CONSOLE_NAME_Äß')
            native_plan['id'] = 'synthetic-roundtrip'
            encoded = encode([native_plan]).decode()
            rpc('store_console_import', text=encoded)
            exported = rpc('store_console_export', id=native_plan['id'])['payload'][
                'files'
            ][0]
            assert exported == encoded
            page.get_by_role('button', name='Zur Übersicht', exact=True).click()
            page.get_by_role('button', name='Konsole', exact=True).click()
            page.get_by_role('button', name='Planaktionen', exact=True).click()
            page.get_by_role('combobox', name='Plan', exact=True).select_option(
                native_plan['id']
            )
            page.evaluate('async()=>await window.__nte_idle()')
            assert console()['plan']['character_id'] == 'CHAR_AKANE_RIN'
            assert console()['character_known']
            assert (
                page.get_by_role('combobox', name='Charakter', exact=True).input_value()
                == 'AKANE'
            )

            report = page.evaluate('window.__nte_debug_report()')
            assert 'PRIVATE_CONSOLE_NAME' not in report and chosen not in report
            observations.append(
                {
                    'browser': browser_name,
                    'case': 'native_worker_roundtrip_privacy',
                    'result': 'PASS',
                }
            )
            # A separate stale tab must never overwrite any active file, in one transaction.
            for kind in ['comparisons', 'inventory', 'plans', 'delete']:
                ctx = browser.new_context(has_touch=True)
                ns['listen'](ctx, browser_name + ' two tabs ' + kind, errors)
                a, b = ctx.new_page(), ctx.new_page()
                for tab in [a, b]:
                    tab.goto(ns['origin'] + '/')
                    ns['ready'](tab)
                message_a = {'op': 'store_named', 'name': 'A'}
                message_b = {'op': 'store_named', 'name': 'B'}
                if kind == 'inventory':
                    from nte_gear_optimizer_app.inventory_canonical import seal

                    doc = json.loads(inv)
                    first = copy.deepcopy(doc['records'][0])
                    second = copy.deepcopy(first)
                    second['id'] = '00000002-0000-4000-8000-000000000099'
                    doc['records'] = [seal(second)]
                    # Use the existing native exporter to preserve file checksum.
                    from nte_gear_optimizer_app.inventory_store import InventoryStore
                    from nte_gear_optimizer_app.legacy_reference import (
                        load_extended_catalog,
                    )
                    import tempfile

                    with tempfile.TemporaryDirectory() as folder:
                        store = InventoryStore(folder, load_extended_catalog(), 'same')
                        store.commit(records=doc['records'])
                        inv_b = store.export()[0].decode()
                    message_a = {'op': 'store_import', 'type': 'inventory', 'text': inv}
                    message_b = {
                        'op': 'store_import',
                        'type': 'inventory',
                        'text': inv_b,
                    }
                elif kind == 'plans':
                    message_a = {'op': 'store_console_new'}
                    message_b = {'op': 'store_console_new'}
                if kind == 'delete':
                    a.evaluate(
                        "async()=>await window.__nte_rpc({op:'store_named',name:'Synthetic deletion'})"
                    )
                    for tab in [a, b]:
                        tab.reload()
                        ns['ready'](tab)
                    identifier = a.evaluate(
                        '()=>window.__nte_state().storage.named[0].id'
                    )
                    message_a = {'op': 'store_delete_named', 'id': identifier}
                a.evaluate('async m=>await window.__nte_rpc(m)', message_a)
                stored = a.evaluate(
                    "async()=>{const io=await import('./database.js');const db=await io.openDatabase();const result=await io.readFiles(db);db.close();return result;}"
                )
                comparison_before = b.evaluate(
                    "()=>{const s=window.__nte_state();return Object.fromEntries(['step','character_id','ark_id','profile_id','branch_id','ark_level','white_panel_base','current','x','y','profile','result'].map(k=>[k,s[k]]));}"
                )
                named_before = b.evaluate('()=>window.__nte_state().storage.named')
                outcome = b.evaluate(
                    'async m=>{try{await window.__nte_rpc(m);return {rejected:false};}catch(e){return {rejected:true,message:String(e.message||e)};}}',
                    message_b,
                )
                # E02 makes a failed explicit comparison save reject instead
                # of returning a speculative success. Keep all original DB and
                # visible-conflict assertions, plus draft/named-list identity.
                if message_b['op'] == 'store_named':
                    assert (
                        outcome['rejected']
                        and 'In einem anderen Tab geändert' in outcome['message']
                    ), outcome
                    comparison_after = b.evaluate(
                        "()=>{const s=window.__nte_state();return Object.fromEntries(['step','character_id','ark_id','profile_id','branch_id','ark_level','white_panel_base','current','x','y','profile','result'].map(k=>[k,s[k]]));}"
                    )
                    assert comparison_after == comparison_before
                    assert (
                        b.evaluate('()=>window.__nte_state().storage.named')
                        == named_before
                    )
                else:
                    assert not outcome['rejected'], outcome
                after = b.evaluate(
                    "async()=>{const io=await import('./database.js');const db=await io.openDatabase();const result=await io.readFiles(db);db.close();return result;}"
                )
                assert stored == after
                # Render the pending state notice through existing Library call.
                b.locator('#library').click()
                b.get_by_role('button', name='Konsole', exact=True).click()
                # Existing helper evaluates a function through Playwright's
                # trusted protocol; wait_for_function uses eval under this CSP.
                ns['until'](
                    b,
                    "document.getElementById('library-notice').textContent.includes('In einem anderen Tab geändert. Bitte neu laden.')",
                    timeout=10000,
                )
                assert (
                    'In einem anderen Tab geändert. Bitte neu laden.'
                    in b.locator('#storage-status').inner_text()
                )
                observations.append(
                    {
                        'browser': browser_name,
                        'case': 'two_tabs_' + kind,
                        'explicit_rejection': outcome['rejected'],
                        'database_bytes_unchanged': True,
                        'comparison_draft_unchanged': message_b['op'] == 'store_named',
                        'result': 'PASS',
                    }
                )
                ctx.close()
            # Real 2,000-module data from the same existing native CI preparer.
            from d1_prepare_fixture import prepare as prepare_console

            data_folder = ns['out'] / ('console_2000_' + browser_name)
            data_folder.mkdir()
            prepare_console(data_folder)
            raw_files = {
                p.relative_to(data_folder).as_posix(): p.read_text(encoding='utf-8')
                for p in data_folder.rglob('*')
                if p.is_file()
            }
            bulk_context = browser.new_context(
                has_touch=True, viewport={'width': 412, 'height': 860}
            )
            ns['listen'](bulk_context, browser_name + ' bulk/offline', errors)
            bulk_page = bulk_context.new_page()
            bulk_page.goto(ns['origin'] + '/')
            ns['ready'](bulk_page)
            bulk_page.evaluate(
                "async files=>{const io=await import('./database.js');const db=await io.openDatabase();await io.writeFiles(db,{files,removed:[],expected:{}});db.close();}",
                raw_files,
            )
            bulk_page.reload()
            ns['ready'](bulk_page)
            bulk_page.locator('#library').click()
            started = __import__('time').perf_counter()
            bulk_page.get_by_role('button', name='Konsole', exact=True).click()
            bulk_page.locator('#console-list button').first.wait_for()
            open_ms = (__import__('time').perf_counter() - started) * 1000
            bulk_state = bulk_page.evaluate(
                "async()=>{const s=await window.__nte_rpc({op:'store_console_state'});return s.payload;}"
            )
            assert len(bulk_state['rows']) == 2000
            bulk_page.locator('#console-list').hover()
            bulk_page.evaluate(
                '()=>{window.__d2_frames=[];window.__d2_frame_active=true;let previous=performance.now();function tick(now){if(!window.__d2_frame_active)return;window.__d2_frames.push(now-previous);previous=now;requestAnimationFrame(tick);}requestAnimationFrame(tick);}'
            )
            bulk_page.mouse.wheel(0, 1800)
            bulk_page.wait_for_timeout(1200)
            frames = bulk_page.evaluate(
                '()=>{window.__d2_frame_active=false;return window.__d2_frames;}'
            )
            pool = bulk_page.locator('#console-list .console-module-row').count()
            assert pool < 20
            observations.append(
                {
                    'browser': browser_name,
                    'case': 'console_2000_virtual_list',
                    'result': 'PASS',
                    'rows': 2000,
                    'pooled_rows': pool,
                    'open_ms': open_ms,
                    'frame_durations_ms': frames,
                    'scope': 'CI browser timings, not Samsung screen presentation',
                }
            )

            # A selected list piece must not own a drag of another placed piece.
            def bulk_rpc(action, **extra):
                return bulk_page.evaluate(
                    'async m=>await window.__nte_rpc(m)',
                    {'op': 'store_console_' + action, **extra},
                )['payload']

            a_id, b_id = [r['id'] for r in bulk_state['rows'][:2]]
            b_state = bulk_rpc('select', id=b_id, force=True)
            anchor = b_state['anchors'][0]
            bulk_rpc('drop', id=b_id, row=anchor[0], column=anchor[1])
            bulk_page.get_by_role('button', name='Zur Übersicht', exact=True).click()
            bulk_page.get_by_role('button', name='Konsole', exact=True).click()
            bulk_page.locator('#console-list button').first.click()
            bulk_page.evaluate('async()=>await window.__nte_idle()')
            assert bulk_rpc('state')['selected'] == a_id
            placed = next(
                p
                for p in bulk_rpc('state')['plan']['placements']
                if p['item_id'] == b_id
            )
            cell = bulk_page.locator(
                '[data-cell="' + str(placed['row']) + ',' + str(placed['column']) + '"]'
            )
            cell.scroll_into_view_if_needed()
            box = cell.bounding_box()
            x, y = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2
            bulk_page.mouse.move(x, y)
            bulk_page.mouse.down()
            bulk_page.wait_for_timeout(300)
            during = bulk_rpc('state')
            assert during['selected'] == b_id
            target = next(
                a for a in during['anchors'] if a != [placed['row'], placed['column']]
            )
            target_box = bulk_page.locator(
                '[data-cell="' + str(target[0]) + ',' + str(target[1]) + '"]'
            ).bounding_box()
            bulk_page.mouse.move(
                target_box['x'] + target_box['width'] / 2,
                target_box['y'] + target_box['height'] / 2,
                steps=10,
            )
            bulk_page.mouse.up()
            bulk_page.evaluate('async()=>await window.__nte_idle()')
            after = bulk_rpc('state')
            assert not any(p['item_id'] == a_id for p in after['plan']['placements'])
            assert [
                after['plan']['placements'][0][k] for k in ['row', 'column']
            ] == target
            observations.append(
                {
                    'browser': browser_name,
                    'case': 'selected_A_drag_owns_B',
                    'result': 'PASS',
                }
            )
            # Native browser lostpointercapture, not a synthetic dispatchEvent.
            bulk_page.evaluate(
                "()=>document.addEventListener('pointerdown',e=>window.__d2_pointer=e.pointerId)"
            )
            placed = after['plan']['placements'][0]
            cell = bulk_page.locator(
                '[data-cell="' + str(placed['row']) + ',' + str(placed['column']) + '"]'
            )
            cell.scroll_into_view_if_needed()
            box = cell.bounding_box()
            x, y = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2
            before = after['plan']
            bulk_page.mouse.move(x, y)
            bulk_page.mouse.down()
            bulk_page.wait_for_timeout(300)
            bulk_page.mouse.move(x + 55, y + 55, steps=6)
            released = bulk_page.evaluate(
                "()=>{const id=window.__d2_pointer;const node=[...document.querySelectorAll('#console-grid button')].find(n=>n.hasPointerCapture(id));if(!node)return false;node.releasePointerCapture(id);return true;}"
            )
            assert released
            bulk_page.mouse.move(x + 65, y + 65)
            bulk_page.mouse.up()
            bulk_page.evaluate('async()=>await window.__nte_idle()')
            assert bulk_rpc('state')['plan'] == before
            observations.append(
                {
                    'browser': browser_name,
                    'case': 'native_lostpointercapture',
                    'result': 'PASS',
                }
            )
            # Real page visibility/focus transition, supported only if observed.
            placed = before['placements'][0]
            cell = bulk_page.locator(
                '[data-cell="' + str(placed['row']) + ',' + str(placed['column']) + '"]'
            )
            cell.scroll_into_view_if_needed()
            box = cell.bounding_box()
            x, y = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2
            bulk_page.mouse.move(x, y)
            bulk_page.mouse.down()
            bulk_page.wait_for_timeout(300)
            bulk_page.mouse.move(x + 70, y + 70, steps=7)
            other = bulk_context.new_page()
            other.bring_to_front()
            hidden = bulk_page.evaluate('document.hidden||!document.hasFocus()')
            bulk_page.bring_to_front()
            bulk_page.mouse.up()
            bulk_page.evaluate('async()=>await window.__nte_idle()')
            if hidden:
                assert bulk_rpc('state')['plan'] == before
                observations.append(
                    {
                        'browser': browser_name,
                        'case': 'native_tab_focus_cancel',
                        'result': 'PASS',
                    }
                )
            else:
                observations.append(
                    {
                        'browser': browser_name,
                        'case': 'native_tab_focus_cancel',
                        'result': 'OPEN',
                        'reason': 'Headless backend did not expose a real visibility/focus transition',
                    }
                )
            other.close()
            bulk_page.screenshot(
                path=str(ns['out'] / (browser_name + '_2000_modules.png'))
            )
            bulk_context.set_offline(True)
            bulk_page.reload()
            ns['ready'](bulk_page)
            bulk_page.locator('#library').click()
            bulk_page.get_by_role('button', name='Konsole', exact=True).click()
            bulk_page.locator('#console-grid').wait_for()
            assert (
                bulk_page.evaluate(
                    "async()=>{const s=await window.__nte_rpc({op:'store_console_state'});return s.payload.rows.length;}"
                )
                == 2000
            )
            observations.append(
                {
                    'browser': browser_name,
                    'case': 'offline_console_restart',
                    'result': 'PASS',
                }
            )
            bulk_context.set_offline(False)
            # Damaged plan file must not block other native stores or the page.
            bulk_page.evaluate(
                "async()=>{const io=await import('./database.js');const db=await io.openDatabase();const files=await io.readFiles(db);if(!files['console_plans.json'])throw Error('Missing fixture plan');await io.writeFiles(db,{files:{'console_plans.json.bak':files['console_plans.json'],'console_plans.json':'{broken'},removed:[],expected:files});db.close();}"
            )
            bulk_page.reload()
            ns['ready'](bulk_page)
            assert (
                bulk_page.evaluate('window.__nte_state().storage.inventory_count')
                == 2000
            )
            bulk_page.locator('#library').click()
            bulk_page.get_by_role('button', name='Konsole', exact=True).click()
            corrupt = bulk_page.evaluate(
                "async()=>{const s=await window.__nte_rpc({op:'store_console_state'});return s.payload;}"
            )
            (ns['out'] / (browser_name + '_backup_recovery.json')).write_text(
                json.dumps(corrupt, ensure_ascii=False, indent=2),
                encoding='utf-8',
                newline='\n',
            )
            assert 'Sicherung des Planstands geladen' in corrupt['notices']
            assert corrupt['plan'] is not None
            observations.append(
                {
                    'browser': browser_name,
                    'case': 'corrupt_primary_valid_backup_recovered',
                    'result': 'PASS',
                }
            )
            # To test the unrecoverable case, both own file and backup must be
            # corrupt. A valid backup is required to recover, not lose the plan.
            bulk_page.evaluate(
                "async()=>{const io=await import('./database.js');const db=await io.openDatabase();const files=await io.readFiles(db);await io.writeFiles(db,{files:{'console_plans.json':'{broken','console_plans.json.bak':'{broken'},removed:[],expected:files});db.close();}"
            )
            bulk_page.reload()
            ns['ready'](bulk_page)
            assert (
                bulk_page.evaluate('window.__nte_state().storage.inventory_count')
                == 2000
            )
            bulk_page.locator('#library').click()
            bulk_page.get_by_role('button', name='Konsole', exact=True).click()
            corrupt = bulk_page.evaluate(
                "async()=>{const s=await window.__nte_rpc({op:'store_console_state'});return s.payload;}"
            )
            (ns['out'] / (browser_name + '_unrecoverable_plan.json')).write_text(
                json.dumps(corrupt, ensure_ascii=False, indent=2),
                encoding='utf-8',
                newline='\n',
            )
            assert (
                'Plan-Datei nicht lesbar; übrige App bleibt nutzbar'
                in corrupt['notices']
            )
            assert corrupt['plan'] is None
            observations.append(
                {
                    'browser': browser_name,
                    'case': 'corrupt_plan_other_domains_available',
                    'result': 'PASS',
                }
            )
            bulk_context.close()
            # Existing write error path applies to consoles without blocking export.
            blocked_context = browser.new_context()
            blocked_context.add_init_script(
                "(()=>{const original=IDBDatabase.prototype.transaction;IDBDatabase.prototype.transaction=function(names,mode,...rest){if(mode==='readwrite')throw new DOMException('Synthetic quota fixture','QuotaExceededError');return original.call(this,names,mode,...rest);};})()"
            )
            ns['listen'](blocked_context, browser_name + ' blocked storage', errors)
            blocked_page = blocked_context.new_page()
            blocked_page.goto(ns['origin'] + '/')
            ns['ready'](blocked_page)
            blocked_page.locator('#library').click()
            blocked_page.get_by_role('button', name='Konsole', exact=True).click()
            blocked_page.get_by_role('button', name='Neuer Plan', exact=True).click()
            blocked_page.locator('#console-grid').wait_for()
            blocked_notice = blocked_page.locator('#storage-status').inner_text()
            (ns['out'] / (browser_name + '_blocked_storage_notice.json')).write_text(
                json.dumps({'notice': blocked_notice}, ensure_ascii=False, indent=2)
                + '\n',
                encoding='utf-8',
                newline='\n',
            )
            # E02 makes the failed write explicit; the permanent footer still
            # offers JSON as the backup. Never accept a false storage success.
            assert 'Nicht gespeichert. Deine Eingaben sind noch da.' in blocked_notice
            assert 'Synthetic quota fixture' in blocked_notice
            assert 'JSON' in blocked_notice
            assert 'Lokal gespeichert.' not in blocked_notice
            exported_blocked = blocked_page.evaluate(
                "async()=>{const s=await window.__nte_rpc({op:'store_console_export'});return s.payload.files;}"
            )
            assert len(exported_blocked) == 1
            observations.append(
                {
                    'browser': browser_name,
                    'case': 'storage_failure_calculation_export_available',
                    'result': 'PASS',
                }
            )
            blocked_context.close()

            ns['audit'](page)
            assert not errors, errors
            context.close()
            browser.close()
except Exception:
    failure = traceback.format_exc()
finally:
    result = {
        'observations': observations,
        'failure': failure,
        'status': 'FAIL' if failure else 'PASS_WITH_DECLARED_OPEN',
    }
    (ns['out'] / 'D2_WEB_RESULT.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n',
        encoding='utf-8',
        newline='\n',
    )
    (ns['out'] / 'D2_WEB_NETWORK.json').write_text(
        json.dumps(ns['network'], indent=2) + '\n', encoding='utf-8', newline='\n'
    )
    ns['server'].shutdown()
assert not failure, failure
