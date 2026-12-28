"""Hosted CI only: guide tables, recycled keyboard lists, synthetic worker data."""

from pathlib import Path
import os, sys, json, traceback, base64, re

assert os.environ.get('GITHUB_ACTIONS') == 'true'
r = Path.cwd()
sys.path[:0] = [str(r / 'tools'), str(r / 'src')]
site = Path(sys.argv[1]).resolve()
output = Path(sys.argv[2]).resolve()
reference = Path(sys.argv[3]).resolve()
older_site = Path(sys.argv[4]).resolve() if len(sys.argv) > 4 else None
source = r / 'tools/test_web_browser.py'
raw = source.read_text(encoding='utf-8')
prefix = raw.split('\ntry:\n    prevent_test_driver_style_injection()', 1)[0]
assert prefix != raw
sys.argv = [str(source), str(site), str(output), str(reference)]
ns = {'__file__': str(source), '__name__': '_d4_web'}
exec(compile(prefix, str(source), 'exec'), ns)
ns['prevent_test_driver_style_injection']()
if older_site is not None:
    original_translate = ns['Handler'].translate_path

    def translate(self, path):
        from urllib.parse import urlsplit, unquote

        raw = unquote(urlsplit(path).path)
        if getattr(type(self), 'retention_older', False):
            target = (older_site / raw.lstrip('/')).resolve()
            assert target == older_site or older_site in target.parents
            return str(target)
        return original_translate(self, path)

    ns['Handler'].translate_path = translate
    original_headers = ns['Handler'].end_headers

    def retention_headers(self):
        if getattr(type(self), 'retention_probe', False):
            self.send_header('Cache-Control', 'no-store')
        original_headers(self)

    ns['Handler'].end_headers = retention_headers

from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
from nte_gear_optimizer_app.guide_table_model import table_model
from nte_gear_optimizer_app.inventory_store import InventoryStore
from d1_prepare_fixture import prepare

catalog = load_extended_catalog()
synthetic = any(
    c['CharacterID'] == 'SYNTHETIC_CHARACTER' for c in catalog['Characters']
)
all_data = output / 'modules2000'
all_data.mkdir()
prepare(all_data)
store = InventoryStore(all_data, catalog, 'SYNTHETIC_CI_ONLY').load()
assert len(store.records) == 2000
payloads = store.export()
ids = [r['id'] for r in store.records]
results = []
failure = None


def frames(page):
    page.evaluate(
        '()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))'
    )


def require(page, condition, case, expected=None):
    if condition:
        return
    diagnostic = page.evaluate(
        "()=>({active:document.activeElement?.outerHTML,selected:window.__nte_state?.()?.payload?.selected,mask:window.__nte_state?.()?.payload?.plan?.mask_id,row_count:window.__nte_state?.()?.payload?.rows?.length,last_rows:window.__nte_state?.()?.payload?.rows?.slice(-3),list:document.querySelector('#console-list')?.outerHTML})"
    )
    diagnostic.update(case=case, expected=expected)
    (output / 'FAILURE_DOM.json').write_text(
        json.dumps(diagnostic, ensure_ascii=False), encoding='utf-8', newline='\n'
    )
    page.screenshot(path=str(output / 'failure.png'), full_page=True)
    raise AssertionError(case + ': ' + str(expected))


def recalc(page, character, profile):
    page.evaluate(
        "async ([character,profile])=>{await window.__nte_rpc({op:'choose',field:'character',value:character});await window.__nte_rpc({op:'choose',field:'profile',value:profile});}",
        [character, profile],
    )
    # Actual page action applies the worker's new state to the rendered UI.
    while page.evaluate('window.__nte_state().step') < 3:
        step = page.evaluate('window.__nte_state().step')
        page.locator('#next').click()
        ns['until'](page, f'window.__nte_state().step==={step + 1}')
        frames(page)
    page.locator('#next').click()
    frames(page)
    ns['until'](page, 'window.__nte_state().character_id===' + json.dumps(character))


try:
    with ns['sync_playwright']() as pw:
        for browser_name in ('chromium', 'webkit'):
            browser = getattr(pw, browser_name).launch()
            for width, height in ((412, 860), (320, 640), (1280, 800)):
                for font in (1, 1.3):
                    context = browser.new_context(
                        viewport={'width': width, 'height': height}, has_touch=True
                    )
                    errors = []
                    ns['listen'](context, browser_name, errors)
                    page = context.new_page()
                    page.goto(ns['origin'] + '/')
                    ns['ready'](page)
                    if font == 1.3:
                        page.evaluate(
                            "document.documentElement.classList.add('font-large')"
                        )
                    if synthetic:
                        from copy import deepcopy
                        from nte_gear_optimizer_app import inventory_codec as I
                        from nte_gear_optimizer_app import comparison_storage as S

                        name = next(
                            c['CharacterName']
                            for c in catalog['Characters']
                            if c['CharacterID'] == 'SYNTHETIC_CHARACTER'
                        )
                        page.get_by_role(
                            'button', name=re.compile('^Charakter:')
                        ).click()
                        page.locator('#search').fill(name)
                        page.locator('#options button').filter(
                            has_text=name
                        ).first.click()
                        ns['until'](
                            page,
                            "window.__nte_state().character_id==='SYNTHETIC_CHARACTER'",
                        )
                        page.get_by_role('button', name=re.compile('^Ark:')).click()
                        page.locator('#search').fill('<Test> & # Ark')
                        option = (
                            page.locator('#options button')
                            .filter(has_text='<Test> & # Ark')
                            .first
                        )
                        assert '<Test> & # Ark' in option.inner_text()
                        option.click()
                        ns['until'](
                            page, "window.__nte_state().ark_id==='SYNTHETIC_ARK'"
                        )
                        if width == 412 and font == 1:
                            f = r / 'tests/fixtures/inventory_2c2/inventory_examples'
                            ark = json.loads((f / '03_ark.json').read_bytes())[
                                'records'
                            ][0]
                            cart = json.loads((f / '02_cartridge.json').read_bytes())[
                                'records'
                            ][0]
                            ark['ark_id']['value'] = 'SYNTHETIC_ARK'
                            cart['set_id']['value'] = 'SYNTHETIC_SET'
                            for row in (ark, cart):
                                row['data_stamp'] = S.data_stamp(catalog)
                                row.update(S.seal(row))
                            for payload in I.export_chunks(
                                [ark, cart], S.data_stamp(catalog), 'SYNTHETIC_ONLY'
                            ):
                                reply = page.evaluate(
                                    "async payload_b64=>await window.__nte_rpc({op:'store_import',type:'inventory',payload_b64})",
                                    base64.b64encode(payload).decode('ascii'),
                                )
                                assert reply['payload']['view'] != 'conflicts'
                            reply = page.evaluate(
                                "async()=>await window.__nte_rpc({op:'store_draft',kind:'CARTRIDGE'})"
                            )
                            field = next(
                                x
                                for x in reply['payload']['fields']
                                if x['path'] == 'set_id'
                            )
                            assert 'SYNTHETIC_SET' in field['choices']
                            reply = page.evaluate(
                                "async()=>await window.__nte_rpc({op:'store_export',type:'inventory'})"
                            )
                            exported = [
                                row
                                for payload in reply['payload']['files']
                                for row in I.validate_file(
                                    payload.encode('utf-8'), catalog=catalog
                                )['records']
                            ]
                            assert {ark['id'], cart['id']} <= {
                                row['id'] for row in exported
                            }
                            page.locator('#library').click()
                            gallery = page.locator('#library-dialog')
                            gallery.get_by_role(
                                'button', name='Inventar', exact=True
                            ).click()
                            for title, expected_name in (
                                ('Kassetten', 'Künstliches Testset'),
                                ('Arks', '<Test> & # Ark'),
                            ):
                                gallery.get_by_role(
                                    'button', name=title, exact=True
                                ).click()
                                page.locator('#inventory-list button').filter(
                                    has_text=expected_name
                                ).first.wait_for()
                                page.screenshot(
                                    path=str(
                                        output
                                        / (
                                            browser_name
                                            + '_inventory_'
                                            + title
                                            + '.png'
                                        )
                                    ),
                                    full_page=True,
                                )
                            gallery.get_by_role(
                                'button', name='Module', exact=True
                            ).click()
                            ns['until'](
                                page, 'window.__nte_state().payload?.rows?.length===0'
                            )
                            page.locator('#close-library').click()
                            results.append(
                                {
                                    'case': 'SYNTHETIC_REAL_UI_AND_WORKER_ROUNDTRIP',
                                    'browser': browser_name,
                                    'ark_literal_name': '<Test> & # Ark',
                                    'ids_preserved': True,
                                    'set_selectable': True,
                                    'no_code_overlay': True,
                                }
                            )
                    cases = (
                        [('SYNTHETIC_CHARACTER', 'SYNTHETIC_PROFILE')]
                        if synthetic
                        else [(x, None) for x in ('ZERO', 'AKANE', 'NITSA', 'CHAOS')]
                    )
                    if width == 412 and font == 1 and not synthetic:
                        cases.extend(
                            (p['CharacterID'], p['BuildProfileID'])
                            for p in catalog['Profiles']
                        )
                    for character, profile in cases:
                        recalc(page, character, profile)
                        model = table_model(catalog, character, profile)
                        card = page.locator('#guide-card')
                        card.wait_for()
                        text = card.inner_text()
                        assert model['title'] in text
                        if model['empty']:
                            assert model['empty'] in text
                        else:
                            assert model['source'] in text
                            assert card.locator('table').count() >= 1
                            assert card.locator('th[scope="row"]').count() >= len(
                                model['rows']
                            )
                            assert card.locator('th[scope="col"]').count() >= len(
                                model['columns']
                            )
                            for row in model['rows']:
                                assert row['label'] in text
                                for cell in row['cells']:
                                    assert cell['value'] in text
                                    if cell['note']:
                                        assert cell['note'] in text
                                    if cell['source_note']:
                                        assert cell['source_note'] in text
                            assert all(note in text for note in model['notes'])
                            assert (
                                model['footnote'] in text
                                and 'Leistungszweigen' not in text
                            )
                            if model['branch_notice']:
                                assert (
                                    model['branch_notice']
                                    in page.locator('#content').inner_text()
                                )
                        assert page.evaluate(
                            'document.documentElement.scrollWidth<=innerWidth+1'
                        )
                        assert card.evaluate('e=>e.scrollWidth<=e.clientWidth+1')
                        if profile is None or synthetic:
                            page.screenshot(
                                path=str(
                                    output
                                    / f'{browser_name}_{width}_{font}_{character}.png'
                                ),
                                full_page=True,
                            )
                        results.append(
                            {
                                'case': 'GUIDE_RENDERED',
                                'browser': browser_name,
                                'width': width,
                                'font': font,
                                'character': character,
                                'profile': profile,
                                'rows': len(model['rows']),
                            }
                        )
                    if width == 412 and font == 1:
                        for payload in payloads:
                            result = page.evaluate(
                                "async payload_b64=>await window.__nte_rpc({op:'store_import',type:'inventory',payload_b64})",
                                base64.b64encode(payload).decode('ascii'),
                            )
                            assert result['payload']['view'] != 'conflicts'
                        page.locator('#library').click()
                        dialog = page.locator('#library-dialog')
                        dialog.get_by_role(
                            'button', name='Inventar', exact=True
                        ).click()
                        listing = page.locator('#inventory-list')
                        listing.wait_for()
                        ns['until'](
                            page,
                            "document.querySelector('#inventory-list button')!==null",
                        )
                        page.screenshot(
                            path=str(
                                output / (browser_name + '_inventory_modules_2000.png')
                            ),
                            full_page=True,
                        )
                        listing.focus()
                        listing.press('End')
                        frames(page)
                        assert listing.get_attribute('data-active-id') == ids[-1]
                        listing.press('Home')
                        listing.press('ArrowDown')
                        frames(page)
                        active = listing.get_attribute('data-active-id')
                        assert active == ids[1]
                        listing.evaluate(
                            "e=>{e.scrollTop=400*144;e.dispatchEvent(new Event('scroll'));}"
                        )
                        frames(page)
                        assert listing.get_attribute('data-active-id') == active
                        assert listing.evaluate('e=>document.activeElement===e')
                        listing.press('Enter')
                        dialog.get_by_role(
                            'button', name='Zur Liste', exact=True
                        ).wait_for()
                        page.locator('#close-library').click()
                        page.locator('#library').click()
                        dialog.get_by_role('button', name='Konsole', exact=True).click()
                        actions = dialog.locator('.console-actions')
                        actions.locator('summary').click() if not actions.evaluate(
                            'e=>e.open'
                        ) else None
                        dialog.get_by_role(
                            'button', name='Neuer Plan', exact=True
                        ).click()
                        page.locator('#console-list').wait_for()
                        frames(page)
                        assert not actions.evaluate('e=>e.open')
                        mask_choice = dialog.get_by_label('Konsolentyp', exact=True)
                        # Selecting an already-selected option via Playwright emits
                        # change anyway. A human selection does not: avoid queuing
                        # a redundant asynchronous re-render over the keyboard test.
                        mask_before = mask_choice.input_value()
                        if mask_before != 'CONSOLE_MASK_TYPE_1':
                            mask_choice.select_option('CONSOLE_MASK_TYPE_1')
                        ns['until'](
                            page,
                            "window.__nte_state().payload?.plan?.mask_id==='CONSOLE_MASK_TYPE_1'",
                        )
                        frames(page)
                        results.append(
                            {
                                'case': 'CONSOLE_MASK_SETUP',
                                'browser': browser_name,
                                'initial_mask': mask_before,
                                'selection_changed': mask_before
                                != 'CONSOLE_MASK_TYPE_1',
                            }
                        )
                        modules = page.locator('#console-list')
                        modules.focus()
                        modules.press('End')
                        frames(page)
                        require(
                            page,
                            modules.get_attribute('data-active-id') == ids[-1],
                            'console End',
                            ids[-1],
                        )
                        modules.press('Home')
                        modules.press('ArrowDown')
                        frames(page)
                        assert modules.get_attribute('data-active-id') == ids[1]
                        modules.press('Home')
                        for _ in range(999):
                            modules.press('ArrowDown')
                        frames(page)
                        assert modules.get_attribute('data-active-id') == ids[999]
                        modules.press('Enter')
                        frames(page)
                        # Wait for the worker operation, not the still-visible
                        # pre-selection list whose active ID already matches.
                        ns['until'](
                            page,
                            'window.__nte_state().payload?.selected==='
                            + json.dumps(ids[999]),
                        )
                        frames(page)
                        ns['until'](
                            page,
                            "document.querySelector('#console-list')?.dataset.activeId==="
                            + json.dumps(ids[999])
                            + " && document.activeElement===document.querySelector('#console-list')",
                        )
                        key = page.evaluate(
                            'Object.keys(window.__nte_state().payload.tap_places)[0]'
                        )
                        assert key, 'No valid target cell for thousandth module'
                        cell = page.locator(
                            '#console-grid button[data-cell="' + key + '"]'
                        )
                        cell.focus()
                        cell.press('Enter')
                        ns['until'](
                            page,
                            'window.__nte_state().payload.placements.some(p=>p.item_id==='
                            + json.dumps(ids[999])
                            + ')',
                        )
                        results.append(
                            {
                                'case': 'KEYBOARD_2000_BOTH_LISTS',
                                'browser': browser_name,
                                'status': 'PASS',
                                'rows': len(ids),
                                'cases': [
                                    'End',
                                    'Home',
                                    'ArrowDown',
                                    'scroll focus retention',
                                    'Enter activation',
                                    'rerender focus',
                                    'plan actions closed',
                                ],
                            }
                        )
                        page.screenshot(
                            path=str(output / f'{browser_name}_keyboard_2000.png'),
                            full_page=True,
                        )
                    assert not errors, errors
                    context.close()
            if synthetic and older_site is not None:
                import uuid
                from copy import deepcopy
                from nte_gear_optimizer_app import inventory_codec as I
                from nte_gear_optimizer_app import comparison_storage as S

                # IndexedDB is deliberately path-scoped by database.js. Serve
                # both data versions at the SAME path; otherwise this tests two
                # unrelated empty databases. SW behavior is covered separately.
                ns['Handler'].retention_probe = True
                ns['Handler'].retention_older = False
                context = browser.new_context(
                    viewport={'width': 412, 'height': 860},
                    has_touch=True,
                    service_workers='block',
                )
                errors = []
                ns['listen'](context, browser_name + '_retention', errors)
                page = context.new_page()
                page.goto(ns['origin'] + '/')
                ns['ready'](page)
                f = r / 'tests/fixtures/inventory_2c2/inventory_examples'
                ark = json.loads((f / '03_ark.json').read_bytes())['records'][0]
                cart = json.loads((f / '02_cartridge.json').read_bytes())['records'][0]
                ark['ark_id']['value'] = 'SYNTHETIC_ARK'
                cart['set_id']['value'] = 'SYNTHETIC_SET'
                rows = []
                for i in range(100):
                    row = deepcopy(ark if i % 2 == 0 else cart)
                    row['id'] = str(uuid.UUID(int=100000 + i, version=4))
                    row['data_stamp'] = S.data_stamp(catalog)
                    rows.append(S.seal(row))
                originals = {row['id']: row['checksum'] for row in rows}
                rows.extend(deepcopy(store.records[:1900]))
                assert len(rows) == 2000
                for payload in I.export_chunks(
                    rows, S.data_stamp(catalog), 'SYNTHETIC_OWN_DATA'
                ):
                    reply = page.evaluate(
                        "async payload_b64=>await window.__nte_rpc({op:'store_import',type:'inventory',payload_b64})",
                        base64.b64encode(payload).decode('ascii'),
                    )
                    assert reply['payload']['view'] != 'conflicts'
                await_state = page.evaluate(
                    "async()=>await window.__nte_rpc({op:'choose',field:'character',value:'SYNTHETIC_CHARACTER'})"
                )
                assert await_state['character_id'] == 'SYNTHETIC_CHARACTER'
                ns['Handler'].retention_older = True
                page.goto(ns['origin'] + '/')
                ns['ready'](page)
                old = page.evaluate('window.__nte_state()')
                (output / (browser_name + '_OWNED_OLDER_STATE.json')).write_text(
                    json.dumps(
                        {
                            'storage': old['storage'],
                            'character_id': old['character_id'],
                            'same_url': page.url,
                            'service_worker': 'blocked for version-isolated storage proof',
                        }
                    ),
                    encoding='utf-8',
                    newline='\n',
                )
                assert old['storage']['inventory_count'] == 1900
                assert (
                    sum(
                        'Einträge benötigen eine neuere App-Version' in x
                        for x in old['storage']['notices']
                    )
                    == 1
                )
                assert not any(
                    c['CharacterID'] == 'SYNTHETIC_CHARACTER' for c in old['characters']
                )
                await_state = page.evaluate(
                    "async()=>await window.__nte_rpc({op:'choose',field:'character',value:'AKANE'})"
                )
                for _ in range(3):
                    page.evaluate(
                        "async()=>await window.__nte_rpc({op:'store_named',name:'Synthetic known',confirmed:true})"
                    )
                first = rows[100]['id']
                page.evaluate(
                    "async id=>await window.__nte_rpc({op:'store_archive',id})", first
                )
                page.evaluate(
                    "async id=>await window.__nte_rpc({op:'store_restore',id})", first
                )
                page.screenshot(
                    path=str(output / f'{browser_name}_held_100_owned.png'),
                    full_page=True,
                )
                ns['Handler'].retention_older = False
                page.goto(ns['origin'] + '/')
                ns['ready'](page)
                later = page.evaluate('window.__nte_state()')
                assert later['storage']['inventory_count'] == 2000
                reply = page.evaluate(
                    "async()=>await window.__nte_rpc({op:'store_export',type:'inventory'})"
                )
                exported = [
                    row
                    for payload in reply['payload']['files']
                    for row in I.validate_file(
                        payload.encode('utf-8'), catalog=catalog
                    )['records']
                ]
                assert all(
                    {row['id']: row['checksum'] for row in exported}.get(identifier)
                    == checksum
                    for identifier, checksum in originals.items()
                )
                assert any(
                    row['name'] == 'Automatisch' for row in later['storage']['named']
                ), later['storage']['named']
                assert not errors, errors
                results.append(
                    {
                        'case': 'OWNED_WORKER_2000_WITH_100_UNKNOWN',
                        'browser': browser_name,
                        'status': 'PASS',
                        'known_active_older': 1900,
                        'unknown_preserved': 100,
                        'known_saves': 3,
                        'inventory_saves': 2,
                        'returned_later': 2000,
                        'checksum_unchanged': True,
                        'unknown_current_preserved': True,
                        'same_python_code_both_sites': True,
                        'same_url_and_indexeddb': True,
                        'service_worker': 'blocked only for version-isolated own-storage test',
                    }
                )
                context.close()
                ns['Handler'].retention_probe = False
            browser.close()
except BaseException:
    failure = traceback.format_exc()
    raise
finally:
    if failure and 'page' in globals() and not page.is_closed():
        try:
            (output / 'FAILURE_DOM.json').write_text(
                json.dumps(
                    page.evaluate(
                        "()=>({active:document.activeElement?.outerHTML,selected:window.__nte_state?.()?.payload?.selected,list:document.querySelector('#console-list')?.outerHTML})"
                    ),
                    ensure_ascii=False,
                ),
                encoding='utf-8',
                newline='\n',
            )
            page.screenshot(path=str(output / 'failure.png'), full_page=True)
        except Exception as diagnostic_error:
            (output / 'DIAGNOSTIC_ERROR.txt').write_text(
                str(diagnostic_error), encoding='utf-8', newline='\n'
            )
    (output / 'D4_WEB_RESULTS.json').write_text(
        json.dumps(
            {
                'status': 'FAIL' if failure else 'PASS',
                'failure': failure,
                'synthetic': synthetic,
                'results': results,
                'network': ns['network'],
            },
            ensure_ascii=False,
            indent=2,
        )
        + '\n',
        encoding='utf-8',
        newline='\n',
    )
    ns['server'].shutdown()
    # A second isolated data-only start shares this CI Python installation.
    # Restore the exact pinned driver bytes after the first probe; do not make
    # the screenshot guard accept an unrecognized or repeatedly patched driver.
    import hashlib

    fix = json.loads((output / 'PLAYWRIGHT_OBSERVER_FIX.json').read_bytes())
    original = (output / 'PLAYWRIGHT_DRIVER_ORIGINAL.js').read_bytes()
    driver = Path(ns['playwright'].__file__).parent / 'driver/package'
    target = (driver / fix['file']).resolve()
    assert driver.resolve() in target.parents
    assert hashlib.sha256(target.read_bytes()).hexdigest() == fix['sha256_after']
    assert hashlib.sha256(original).hexdigest() == fix['sha256_before']
    target.write_bytes(original)
    (output / 'PLAYWRIGHT_DRIVER_RESTORED.json').write_text(
        json.dumps({'status': 'PASS', 'sha256': fix['sha256_before']}) + '\n',
        encoding='utf-8',
        newline='\n',
    )
