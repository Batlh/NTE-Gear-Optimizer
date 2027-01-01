"""Hosted Chromium/WebKit: real reset buttons, exact notice and page top."""

from pathlib import Path
import json, os, sys, traceback

assert os.environ.get('GITHUB_ACTIONS') == 'true'
source = Path('ci/phase2d5c/web.py').resolve()
raw = source.read_text(encoding='utf-8').split(
    "\ntry:\n    with ns['sync_playwright']()"
)[0]
raw = raw.replace('build/d5c_web', 'build/d5d_web')
ns0 = {'__file__': str(source), '__name__': '_d5d_web_base'}
exec(compile(raw, str(source), 'exec'), ns0)
ns = ns0['ns']
out = ns0['out']
rpc = ns0['rpc']
stable = ns0['stable']
loaded = ns0['loaded']
rows = []
failure = None
try:
    with ns['sync_playwright']() as pw:
        for browser_name in ('chromium', 'webkit'):
            browser = getattr(pw, browser_name).launch()
            context = browser.new_context(
                viewport={'width': 390, 'height': 844}, has_touch=True
            )
            page = context.new_page()
            loaded(page)
            page.evaluate(
                "async()=>await window.__nte_rpc({op:'choose',field:'character',value:'AKANE'})"
            )
            page.evaluate(
                "async()=>await window.__nte_rpc({op:'property',field:'ark_level',value:'80'})"
            )
            rpc(page, op='store_named', name='Synthetic earlier')
            rpc(page, op='store_named', name='Synthetic later')
            before = rpc(page, op='store_export', type='comparisons')['files']
            page.reload()
            ns['ready'](page)
            stable(page)
            page.evaluate('window.scrollTo(0,document.body.scrollHeight)')
            page.locator('#library').click()
            page.get_by_role('button', name='Neuer Vergleich', exact=True).click()
            ns['until'](page, 'window.__nte_state().character_id===null')
            stable(page)
            assert (
                page.locator('#storage-status')
                .inner_text()
                .find('Der vorherige Vergleich ist gespeichert als „Synthetic later“.')
                >= 0
            )
            assert page.evaluate('window.scrollY') == 0
            assert rpc(page, op='store_export', type='comparisons')['files'] == before
            page.screenshot(
                path=str(out / f'{browser_name}_saved_hint_top.png'), full_page=True
            )
            rows.append(
                {
                    'browser': browser_name,
                    'case': 'D01_SAVED_IDENTITY_LATEST_HINT_TOP',
                    'status': 'PASS',
                }
            )
            page.locator('#library').click()
            page.get_by_role('button', name='Neuer Vergleich', exact=True).click()
            stable(page)
            assert not page.locator('#library-dialog').evaluate('e=>e.open')
            assert (
                'Der vorherige Vergleich'
                not in page.locator('#storage-status').inner_text()
            )
            rows.append(
                {
                    'browser': browser_name,
                    'case': 'D01_EMPTY_NO_QUESTION_NO_HINT',
                    'status': 'PASS',
                }
            )
            page.evaluate(
                "async()=>await window.__nte_rpc({op:'choose',field:'character',value:'AKANE'})"
            )
            page.reload()
            ns['ready'](page)
            stable(page)
            state = page.evaluate('window.__nte_state().character_id')
            page.locator('#library').click()
            page.get_by_role('button', name='Neuer Vergleich', exact=True).click()
            page.get_by_role('button', name='Abbrechen', exact=True).click()
            stable(page)
            assert page.evaluate('window.__nte_state().character_id') == state
            page.get_by_role('button', name='Neuer Vergleich', exact=True).click()
            save_button = page.get_by_role(
                'button', name='Speichern und neu beginnen', exact=True
            )
            save_button.wait_for(state='visible')
            assert save_button.count() == 1
            page.get_by_role(
                'button', name='Ohne Speichern neu beginnen', exact=True
            ).click()
            stable(page)
            assert page.evaluate('window.__nte_state().character_id') is None
            assert rpc(page, op='store_export', type='comparisons')['files'] == before
            rows.append(
                {
                    'browser': browser_name,
                    'case': 'D01_CANCEL_THEN_DISCARD_NO_NAMED_RECORD_CHANGE',
                    'status': 'PASS',
                }
            )
            context.close()
            browser.close()
except Exception:
    failure = traceback.format_exc()
finally:
    (out / 'RESULT.json').write_text(
        json.dumps(
            {
                'status': 'PASS' if failure is None else 'FAIL',
                'cases': rows,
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
