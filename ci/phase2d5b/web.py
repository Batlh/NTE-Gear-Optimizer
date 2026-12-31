"""Hosted browsers: real approved names, content heights, persistence and keyboard."""

import base64, json, os, sys, traceback, time
from pathlib import Path
from copy import deepcopy

assert os.environ.get('GITHUB_ACTIONS') == 'true'
r = Path.cwd()
sys.path[:0] = [str(r / 'tools'), str(r / 'src'), str(r / 'tests')]
source = r / 'tools/test_web_browser.py'
prefix = source.read_text(encoding='utf-8').split(
    '\ntry:\n    prevent_test_driver_style_injection()', 1
)[0]
sys.argv = [
    str(source),
    'build/web-ci',
    'build/d5b_web',
    'build/native-web-reference.json',
]
ns = {'__file__': str(source), '__name__': '_d5b_web'}
exec(compile(prefix, str(source), 'exec'), ns)
ns['prevent_test_driver_style_injection']()
out = ns['out']
results = []
failure = None
from test_2d5b_data_and_roundtrip import records, APPROVAL
from nte_gear_optimizer_app import (
    comparison_storage as S,
    console_plans as C,
    console_transfer as T,
)
from nte_gear_optimizer_app.inventory_codec import export_chunks
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
from nte_gear_optimizer_app.viewmodel import ComparisonViewModel
from nte_gear_optimizer_app.game_names import name_pair
from d1_prepare_fixture import prepare

catalog = load_extended_catalog()
version = ns['metadata']['app_version']
rows, stamp = records()
# Approved long names only; synthetic piece ownership and values.
long_names = [
    'Die Guten, die Schlechten und die Bitteren',
    'Der Regen, der die Welt erschütterte',
    'Purpur: Zwillingsschmetterlinge',
]
f = r / 'tests/fixtures/inventory_2c2/inventory_examples'
for i, name in enumerate(long_names, 50):
    n = next(
        n
        for n in catalog['Names']
        if n['DisplayName'] == name and n['Language'] == 'de'
    )
    row = json.loads(
        (
            f / ('03_ark.json' if n['ObjectKind'] == 'ARK' else '02_cartridge.json')
        ).read_bytes()
    )['records'][0]
    row['id'] = f'00000000-0000-4000-8000-{i:012d}'
    row['ark_id' if n['ObjectKind'] == 'ARK' else 'set_id']['value'] = n['ObjectID']
    row['data_stamp'] = deepcopy(stamp)
    rows.append(S.seal(row))
gallery = out / 'native_gallery'
native = InventoryStore(gallery, catalog, version)
plan = native.plan_import(export_chunks(rows, stamp, version)[0])
assert not plan['rejected'] and not plan['deferred'], plan
native.apply_import(plan, {})
exports = native.export()
vm = ComparisonViewModel(catalog)
vm.choose_character('AKANE')
vm.choose_ark('ARK_RAVENOUS_BLADE')
comp = S.make_record(vm, 'Synthetic comparison', stamp)
comparison = S.canonical(S.envelope([comp], stamp, version))
plans = [C.new_plan('AKANE', 'Synthetic plan')]
plan_payload = T.encode(plans).decode()
many = out / 'native2000'
prepare(many)
bulk = InventoryStore(many, catalog, version).load()
# Typical complete cards, not shorter missing-value cards. All inputs are synthetic.
complete_template = json.loads((f / '01_module.json').read_bytes())['records'][0]
complete = []
for row in bulk.records:
    row = deepcopy(row)
    row['sources'].update(deepcopy(complete_template['sources']))
    row['substats'] = deepcopy(complete_template['substats'])
    for sub in row['substats']:
        sub['value']['value'] = '1'
    complete.append(S.seal(row))
bulk.commit(records=complete)
from nte_gear_optimizer_app.inventory_cards import card

assert all(
    len(card(row, catalog)['substats']) == 4 and not card(row, catalog)['missing']
    for row in bulk.records
)
bulk_payloads = bulk.export()
bulk_ids = [row['id'] for row in bulk.records]


def rpc(page, **msg):
    return page.evaluate('async m=>await window.__nte_rpc(m)', msg)['payload']


def imp(page, payload):
    return rpc(
        page,
        op='store_import',
        type='inventory',
        payload_b64=base64.b64encode(payload).decode(),
    )


def files(page):
    return page.evaluate(
        "async()=>{await window.__nte_idle();const m=await import('./database.js');const db=await m.openDatabase();const f=await m.readFiles(db);db.close();return f;}"
    )


def check_cards(page, selector):
    return page.locator(selector).evaluate_all(
        "es=>es.map(e=>{const b=e.getBoundingClientRect();return {height:b.height,scroll:e.scrollHeight,client:e.clientHeight,text:e.textContent,children:[...e.querySelectorAll('strong,small,.inventory-card-main')].map(c=>{const a=c.getBoundingClientRect();return a.left>=b.left-1&&a.right<=b.right+1&&a.top>=b.top-1&&a.bottom<=b.bottom+1;})};})"
    )


try:
    with ns['sync_playwright']() as pw:
        for browser_name in ('chromium', 'webkit'):
            browser = getattr(pw, browser_name).launch()
            selection_context = browser.new_context(
                viewport={'width': 412, 'height': 860}, has_touch=True
            )
            selection_page = selection_context.new_page()
            selection_page.goto(ns['origin'] + '/')
            ns['ready'](selection_page)
            for char_label, identifier in [
                ('Akane Rin', 'ARK_FAR_SIDE_OF_THE_MOON'),
                ('Blackbird', 'ARK_CRIME_AND_PUNISHMENT'),
            ]:
                ns['select'](selection_page, 'Charakter', char_label)
                import re

                selection_page.get_by_role('button', name=re.compile('^Ark:')).tap()
                display = name_pair('ARK', identifier, catalog=catalog)['primary']
                selection_page.locator('#search').fill(display)
                option = selection_page.locator('#options button').filter(
                    has_text=display
                )
                assert option.count() == 1
                option.tap()
                ns['until'](
                    selection_page,
                    'window.__nte_state().ark_id===' + json.dumps(identifier),
                )
                rpc(selection_page, op='store_named', name='Synthetic ' + identifier)
                selection_page.reload()
                ns['ready'](selection_page)
                assert (
                    selection_page.evaluate('window.__nte_state().ark_id') == identifier
                )
                selection_page.screenshot(
                    path=str(out / f'{browser_name}_{identifier}.png'), full_page=True
                )
                results.append(
                    {
                        'case': 'NEW_ARK_REAL_SELECTION_SAVE_REOPEN',
                        'browser': browser_name,
                        'ark': identifier,
                        'status': 'PASS',
                    }
                )
            selection_context.close()
            context = browser.new_context(
                viewport={'width': 412, 'height': 860}, has_touch=True
            )
            errors = []
            ns['listen'](context, browser_name, errors)
            page = context.new_page()
            page.goto(ns['origin'] + '/')
            ns['ready'](page)
            for payload in exports:
                imp(page, payload)
            rpc(
                page,
                op='store_import',
                type='comparisons',
                payload_b64=base64.b64encode(comparison).decode(),
            )
            rpc(page, op='store_console_import', text=plan_payload)
            assert (
                rpc(page, op='store_inventory_index', kind='ARK', archived=False)[
                    'stamp_count'
                ]
                == 0
            )
            language_exports = []
            for language in ('de', 'en'):
                rpc(page, op='store_game_names', language=language)
                inv = rpc(page, op='store_export', type='inventory')['files']
                language_exports.append(
                    (
                        inv,
                        rpc(page, op='store_export', type='comparisons')['files'],
                        rpc(page, op='store_console_export')['files'],
                    )
                )
                for data in inv:
                    checked = InventoryStore(
                        out / f'return_{browser_name}_{language}', catalog, version
                    )
                    preview = checked.plan_import(data.encode('utf-8'))
                    assert not preview['rejected'] and not preview['deferred']
                    checked.apply_import(preview, {})
                    assert checked.export() == [p.encode() for p in inv]
                assert inv == [p.decode() for p in exports]
                before = files(page)
                for payload in exports:
                    imp(page, payload)
                assert files(page) == before, (
                    'Repeated identical inventory import wrote files'
                )
                before = files(page)
                rpc(page, op='store_console_import', text=plan_payload)
                assert files(page) == before, (
                    'Repeated identical plan import wrote files'
                )
                assert (
                    json.loads(rpc(page, op='store_console_export')['files'][0])[
                        'plans'
                    ]
                    == plans
                )
            assert language_exports[0] == language_exports[1]
            exported = rpc(page, op='store_export', type='comparisons')['files'][0]
            rpc(
                page,
                op='store_import',
                type='comparisons',
                payload_b64=base64.b64encode(comparison).decode(),
            )
            after = json.loads(
                rpc(page, op='store_export', type='comparisons')['files'][0]
            )['records']
            assert (
                after[0]['state'] == comp['state']
                and after[1]['state'] == comp['state']
            )
            assert after[1]['name'] == 'Synthetic comparison (2)'
            page.reload()
            ns['ready'](page)
            assert (
                len(
                    json.loads(
                        rpc(page, op='store_export', type='comparisons')['files'][0]
                    )['records']
                )
                == 2
            )
            rpc(page, op='store_game_names', language='de')
            for width, height in ((412, 860), (1280, 800)):
                for large in (False, True):
                    page.set_viewport_size({'width': width, 'height': height})
                    page.evaluate(
                        '(v)=>document.documentElement.classList.toggle("font-large",v)',
                        large,
                    )
                    page.locator('#library').click()
                    dialog = page.locator('#library-dialog')
                    dialog.get_by_role('button', name='Inventar', exact=True).click()
                    for kind, label in [('ARK', 'Arks'), ('CARTRIDGE', 'Kassetten')]:
                        dialog.get_by_role('button', name=label, exact=True).click()
                        ns['until'](
                            page,
                            'document.querySelector("#inventory-list button.inventory-card")!==null',
                        )
                        page.wait_for_timeout(150)
                        cards = check_cards(
                            page, '#inventory-list button.inventory-card'
                        )
                        assert all(
                            c['scroll'] <= c['client'] + 2 and all(c['children'])
                            for c in cards
                        ), cards
                        text = ' '.join(c['text'] for c in cards)
                        for name in long_names:
                            n = next(
                                n for n in catalog['Names'] if n['DisplayName'] == name
                            )
                            if (kind == 'ARK') == (n['ObjectKind'] == 'ARK'):
                                # Keyboard finds any row outside the first viewport, including full title.
                                index = rpc(
                                    page,
                                    op='store_inventory_index',
                                    kind=kind,
                                    archived=False,
                                )['rows']
                                target = next(
                                    row for row in index if name in row['label']
                                )
                                page.locator('#inventory-list').evaluate(
                                    '(e,id)=>e.virtualFocus(id)', target['id']
                                )
                                page.wait_for_timeout(100)
                                assert (
                                    name in page.locator('#inventory-list').inner_text()
                                )
                                cards = check_cards(
                                    page, '#inventory-list button.inventory-card'
                                )
                                assert all(
                                    c['scroll'] <= c['client'] + 2
                                    and all(c['children'])
                                    for c in cards
                                ), cards
                        page.screenshot(
                            path=str(
                                out / f'{browser_name}_{width}_{large}_{kind}.png'
                            ),
                            full_page=True,
                        )
                    # Same real card path used by the swap picker, without changing any input.
                    results.append(
                        {
                            'case': 'LONG_NAME_INVENTORY',
                            'browser': browser_name,
                            'width': width,
                            'large': large,
                            'cards': cards,
                            'status': 'PASS',
                        }
                    )
                    page.locator('#close-library').click()
            page.locator('#library').click()
            page.get_by_role('button', name='Inventar', exact=True).click()
            for kind, label, prefix in [
                ('ARK', 'Arks', 'Ark'),
                ('CARTRIDGE', 'Kassetten', 'Set'),
            ]:
                page.get_by_role('button', name=label, exact=True).click()
                ns['until'](
                    page,
                    'document.querySelector("#inventory-list button.inventory-card")!==null',
                )
                page.locator('#inventory-list button.inventory-card').first.click()
                page.get_by_role('button', name='Bearbeiten', exact=True).click()
                import re

                page.locator('#library-body').get_by_role(
                    'button', name=re.compile('^' + prefix + ':')
                ).click()
                for name in long_names:
                    obj = next(n for n in catalog['Names'] if n['DisplayName'] == name)
                    if (kind == 'ARK') != (obj['ObjectKind'] == 'ARK'):
                        continue
                    page.locator('#search').fill(name)
                    option = page.locator('#options button').filter(has_text=name)
                    assert option.count() == 1
                    option.wait_for(state='visible')
                    page.evaluate(
                        '() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))'
                    )
                    option.wait_for(state='visible')
                    metrics = option.evaluate(
                        'e=>({connected:e.isConnected,selectorOpen:document.getElementById("selector").open,height:e.clientHeight,width:e.clientWidth,scroll:e.scrollWidth,text:e.textContent})'
                    )
                    page.screenshot(
                        path=str(out / f'{browser_name}_{kind}_LONG_CHOOSER.png'),
                        full_page=True,
                    )
                    assert (
                        metrics['connected']
                        and metrics['selectorOpen']
                        and metrics['height'] >= 44
                        and metrics['scroll'] <= metrics['width'] + 1
                    ), metrics
                    english = next(
                        n['DisplayName']
                        for n in catalog['Names']
                        if n['ObjectID'] == obj['ObjectID'] and n['Language'] == 'en'
                    )
                    assert name in metrics['text'] and english in metrics['text']
                    results.append(
                        {
                            'case': 'LONG_NAME_REAL_CHOOSER',
                            'browser': browser_name,
                            'kind': kind,
                            'name': name,
                            'measurements': metrics,
                            'status': 'PASS',
                        }
                    )
                page.locator('#close-selector').click()
                page.get_by_role('button', name='Zur Liste', exact=True).click()
            page.locator('#close-library').click()
            page.set_viewport_size({'width': 412, 'height': 860})
            page.evaluate('document.documentElement.classList.remove("font-large")')
            ns['select'](page, 'Charakter', 'Akane Rin')
            while page.evaluate('window.__nte_state().step') < 2:
                previous = page.evaluate('window.__nte_state().step')
                page.locator('#next').click()
                ns['until'](page, f'window.__nte_state().step==={previous + 1}')
            for large in (False, True):
                page.evaluate(
                    '(v)=>document.documentElement.classList.toggle("font-large",v)',
                    large,
                )
                page.get_by_role(
                    'button', name='Aktuelles Teil – aus Inventar', exact=True
                ).click()
                page.get_by_role('button', name='Kassetten', exact=True).click()
                target = next(
                    row
                    for row in rpc(
                        page,
                        op='store_inventory_index',
                        kind='CARTRIDGE',
                        archived=False,
                    )['rows']
                    if long_names[2] in row['label']
                )
                page.locator('#inventory-list').evaluate(
                    '(e,id)=>e.virtualFocus(id)', target['id']
                )
                page.wait_for_timeout(100)
                cards = check_cards(page, '#inventory-list button.inventory-card')
                assert any(long_names[2] in c['text'] for c in cards)
                assert all(
                    c['scroll'] <= c['client'] + 2 and all(c['children']) for c in cards
                ), cards
                page.screenshot(
                    path=str(out / f'{browser_name}_{large}_TAKE_LONG_SET.png'),
                    full_page=True,
                )
                results.append(
                    {
                        'case': 'LONG_NAME_FROM_INVENTORY',
                        'browser': browser_name,
                        'large': large,
                        'cards': cards,
                        'status': 'PASS',
                    }
                )
                page.locator('#close-library').click()
            # Bulk modules use the real typed index, pool and keyboard; names stay sourced.
            bulk_started = time.perf_counter()
            for payload in bulk_payloads:
                imp(page, payload)
            bulk_import_ms = (time.perf_counter() - bulk_started) * 1000
            for width, height, large, target in (
                (412, 860, False, 2),
                (412, 860, True, 1),
                (1280, 800, False, 3),
                (1280, 800, True, 2),
            ):
                page.set_viewport_size({'width': width, 'height': height})
                page.evaluate(
                    '(v)=>document.documentElement.classList.toggle("font-large",v)',
                    large,
                )
                open_started = time.perf_counter()
                page.locator('#library').click()
                page.get_by_role('button', name='Konsole', exact=True).click()
                # Wait for the rendered state, not an assumed 200 ms worker reply.
                # Same 30 s ceiling as the original Plan selector; assertions below
                # remain unchanged. The selector can disappear into Planaktionen
                # after the asynchronous state arrives.
                rendered = page.wait_for_function(
                    """() => {
                      const visible=e=>!!e&&e.getClientRects().length>0;
                      if(visible(document.getElementById('console-list')))return 'list';
                      if(visible(document.querySelector('select[aria-label="Plan"]')))return 'plan';
                      return false;
                    }""",
                    timeout=30000,
                ).json_value()
                if rendered == 'plan':
                    page.get_by_role('combobox', name='Plan', exact=True).select_option(
                        plans[0]['id']
                    )
                ns['until'](page, 'document.querySelector("#console-list")!==null')
                open_ms = (time.perf_counter() - open_started) * 1000
                listing = page.locator('#console-list')
                page.wait_for_timeout(100)
                metrics = listing.evaluate(
                    "e=>{const b=e.getBoundingClientRect(),body=document.getElementById('library-body').getBoundingClientRect(),board=document.getElementById('console-grid').getBoundingClientRect();return {list:b.toJSON(),body:body.toJSON(),board:board.toJSON(),viewport:innerHeight,cards:[...e.querySelectorAll('button.inventory-card')].map(c=>c.getBoundingClientRect().toJSON())};}"
                )
                complete = [
                    c
                    for c in metrics['cards']
                    if c['top']
                    >= max(metrics['list']['top'], metrics['body']['top'], 0) - 1
                    and c['bottom']
                    <= min(metrics['list']['bottom'], metrics['body']['bottom'], height)
                    + 1
                ]
                print(
                    'GEOMETRY',
                    browser_name,
                    width,
                    large,
                    json.dumps(metrics),
                    flush=True,
                )
                assert (
                    metrics['board']['top'] >= max(0, metrics['body']['top']) - 1
                    and metrics['board']['bottom']
                    <= min(height, metrics['body']['bottom']) + 1
                ), metrics
                assert len(complete) >= target, (
                    browser_name,
                    width,
                    large,
                    target,
                    metrics,
                )
                checks = check_cards(page, '#console-list button.inventory-card')
                assert all(
                    c['scroll'] <= c['client'] + 2 and all(c['children'])
                    for c in checks
                ), checks
                assert listing.locator('button').count() < 30
                page.screenshot(
                    path=str(
                        out / f'{browser_name}_{width}_{large}_CONSOLE_INITIAL.png'
                    ),
                    full_page=True,
                )
                listing.hover()
                scroll_started = time.perf_counter()
                page.mouse.wheel(0, 320)
                ns['until'](page, 'document.querySelector("#console-list").scrollTop>0')
                scroll_ms = (time.perf_counter() - scroll_started) * 1000
                listing.focus()
                listing.press('Home')
                started = time.perf_counter()
                for _ in range(999):
                    listing.press('ArrowDown')
                ns['until'](
                    page,
                    'document.querySelector("#console-list").dataset.activeId==='
                    + json.dumps(bulk_ids[999]),
                )
                page.screenshot(
                    path=str(out / f'{browser_name}_{width}_{large}_CONSOLE.png'),
                    full_page=True,
                )
                results.append(
                    {
                        'case': 'CONSOLE_CONTENT_HEIGHT_AND_1000TH_KEYBOARD',
                        'browser': browser_name,
                        'width': width,
                        'large': large,
                        'complete_modules': len(complete),
                        'heights': [c['height'] for c in metrics['cards']],
                        'keyboard_999_ms': (time.perf_counter() - started) * 1000,
                        'bulk_import_ms': bulk_import_ms,
                        'open_ms': open_ms,
                        'scroll_to_visible_ms': scroll_ms,
                        'status': 'PASS',
                    }
                )
                page.locator('#close-library').click()
            assert not errors, errors
            results.append(
                {
                    'case': 'SYNTHETIC_OLD_STAMP_ROUNDTRIPS_DE_EN',
                    'browser': browser_name,
                    'inventory_export_byte_equal': True,
                    'plan_reimport_no_write': True,
                    'comparison_copy_preserved': True,
                    'status': 'PASS',
                }
            )
            context.close()
            browser.close()
except Exception:
    failure = traceback.format_exc()
    try:
        page.screenshot(path=str(out / 'failure.png'), full_page=True)
    except Exception:
        pass
finally:
    (out / 'RESULT.json').write_text(
        json.dumps(
            {
                'status': 'FAIL' if failure else 'PASS',
                'results': results,
                'failure': failure,
            },
            ensure_ascii=False,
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
    import hashlib

    fix = json.loads((out / 'PLAYWRIGHT_OBSERVER_FIX.json').read_bytes())
    original = (out / 'PLAYWRIGHT_DRIVER_ORIGINAL.js').read_bytes()
    driver = Path(ns['playwright'].__file__).parent / 'driver/package'
    target = (driver / fix['file']).resolve()
    assert driver.resolve() in target.parents
    assert hashlib.sha256(target.read_bytes()).hexdigest() == fix['sha256_after']
    assert hashlib.sha256(original).hexdigest() == fix['sha256_before']
    target.write_bytes(original)
    (out / 'PLAYWRIGHT_DRIVER_RESTORED.json').write_text(
        json.dumps({'status': 'PASS', 'sha256': fix['sha256_before']}) + '\n',
        encoding='utf-8',
        newline='\n',
    )
assert failure is None, failure
