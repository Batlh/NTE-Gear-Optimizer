"""Hosted browsers only: actual 2D-5 cards, filters and guide geometry."""

from pathlib import Path
import os, sys, json, base64, traceback

assert os.environ.get('GITHUB_ACTIONS') == 'true'
r = Path.cwd()
sys.path[:0] = [str(r / 'tools'), str(r / 'src')]
site, output, reference = [Path(p).resolve() for p in sys.argv[1:4]]
source = r / 'tools/test_web_browser.py'
raw = source.read_text(encoding='utf-8').split(
    '\ntry:\n    prevent_test_driver_style_injection()', 1
)[0]
sys.argv = [str(source), str(site), str(output), str(reference)]
ns = {'__name__': '_d5_web', '__file__': str(source)}
exec(compile(raw, str(source), 'exec'), ns)
ns['prevent_test_driver_style_injection']()
from d1_prepare_fixture import prepare
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
from nte_gear_optimizer_app.guide_table_model import table_model

catalog = load_extended_catalog()
data = output / 'inventory2000'
data.mkdir()
prepare(data)
store = InventoryStore(data, catalog, 'SYNTHETIC_CI_ONLY').load()
payloads = store.export()
ids = [row['id'] for row in store.records]
results = []
failure = None
try:
    with ns['sync_playwright']() as pw:
        for browser_name in ('chromium', 'webkit'):
            browser = getattr(pw, browser_name).launch()
            for width, height, font in [
                (375, 667, 1),
                (390, 844, 1.3),
                (430, 932, 1.3),
                (411, 860, 1),
            ]:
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
                for character in ('ZERO', 'DAFFODILL'):
                    page.evaluate(
                        "async c=>{await window.__nte_rpc({op:'choose',field:'character',value:c});await window.__nte_rpc({op:'choose',field:'profile',value:null});}",
                        character,
                    )
                    # UI render uses the same worker state, not a DOM-only fixture.
                    while page.evaluate('window.__nte_state().step') < 3:
                        step = page.evaluate('window.__nte_state().step')
                        page.locator('#next').click()
                        ns['until'](page, f'window.__nte_state().step==={step + 1}')
                    page.locator('#next').click()
                    ns['until'](page, "document.querySelector('#guide-card')!==null")
                    model = table_model(catalog, character)
                    card = page.locator('#guide-card')
                    ns['until'](
                        page,
                        'document.querySelector("#guide-card").textContent.includes('
                        + json.dumps(model['title'])
                        + ')',
                    )
                    text = card.inner_text()
                    for row in model['rows']:
                        assert row['label'] in text
                        assert all(cell['value'] in text for cell in row['cells'])
                    if width == 411:
                        assert card.locator('table').count() == 1, (
                            'GUIDE_STACKED',
                            browser_name,
                            width,
                            font,
                        )
                    assert page.evaluate(
                        'document.documentElement.scrollWidth<=innerWidth+1'
                    )
                    assert card.evaluate('e=>e.scrollWidth<=e.clientWidth+1')
                    page.screenshot(
                        path=str(
                            output / f'{browser_name}_{width}_{font}_{character}.png'
                        ),
                        full_page=True,
                    )
                    results.append(
                        {
                            'case': 'GUIDE_CONTENT_AND_GEOMETRY',
                            'browser': browser_name,
                            'width': width,
                            'font_requested': font,
                            'font_method': 'native page scale Chromium only for 1.15; WebKit 1.15 not claimed'
                            if font == 1.15
                            else 'shipped large-font class'
                            if font == 1.3
                            else 'default',
                            'status': 'PASS',
                        }
                    )
                for payload in payloads:
                    page.evaluate(
                        "async b=>await window.__nte_rpc({op:'store_import',type:'inventory',payload_b64:b})",
                        base64.b64encode(payload).decode(),
                    )
                page.locator('#library').click()
                dialog = page.locator('#library-dialog')
                dialog.get_by_role('button', name='Inventar', exact=True).click()
                ns['until'](
                    page,
                    "document.querySelector('#inventory-list button.inventory-card')!==null",
                )
                listing = page.locator('#inventory-list')
                assert listing.locator('button').count() < 30
                checks = listing.locator('button.inventory-card').evaluate_all(
                    "es=>es.map(e=>({height:e.clientHeight,scroll:e.scrollHeight,children:[...e.querySelectorAll('strong,small,.inventory-card-main')].map(c=>{const a=c.getBoundingClientRect(),b=e.getBoundingClientRect();return a.left>=b.left-1&&a.right<=b.right+1&&a.top>=b.top-1&&a.bottom<=b.bottom+1;})}))"
                )
                assert all(
                    v['scroll'] <= v['height'] + 2 and all(v['children'])
                    for v in checks
                ), checks
                listing.focus()
                listing.press('End')
                ns['until'](
                    page,
                    'document.querySelector("#inventory-list").dataset.activeId==='
                    + json.dumps(ids[-1]),
                )
                listing.press('Home')
                for _ in range(999):
                    listing.press('ArrowDown')
                ns['until'](
                    page,
                    'document.querySelector("#inventory-list").dataset.activeId==='
                    + json.dumps(ids[999]),
                )
                page.screenshot(
                    path=str(output / f'{browser_name}_{width}_{font}_cards.png'),
                    full_page=True,
                )
                dialog.get_by_role('button', name='Typ II', exact=True).click()
                ns['until'](
                    page,
                    "document.querySelector('#library-body button[aria-pressed=true]')?.textContent==='Typ II'",
                )
                # All currently virtualized card titles come from the actual typed row set.
                ns['until'](
                    page,
                    "document.querySelector('#inventory-list .inventory-card-title')!==null",
                )
                typed = page.locator(
                    '#inventory-list .inventory-card-title'
                ).all_text_contents()
                assert typed and all(
                    'II' in name and 'III' not in name for name in typed
                ), typed
                assert not errors, errors
                results.append(
                    {
                        'case': 'CARDS_2000_TYPED_FILTER_AND_1000TH_KEYBOARD',
                        'browser': browser_name,
                        'width': width,
                        'font': font,
                        'card_checks': checks,
                        'status': 'PASS',
                    }
                )
                context.close()
            browser.close()
except Exception:
    failure = traceback.format_exc()
    try:
        page.screenshot(path=str(output / 'failure.png'), full_page=True)
    except Exception:
        pass
finally:
    (output / 'RESULT.json').write_text(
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
    (output / 'NETWORK.json').write_text(
        json.dumps(ns['network'], indent=2) + '\n', encoding='utf-8', newline='\n'
    )
    ns['server'].shutdown()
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

assert failure is None, failure
