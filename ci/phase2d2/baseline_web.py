"""CI-only two actual tabs/Workers, existing UI and native inventory fixtures."""

from pathlib import Path
import os, sys, json, traceback, tempfile

assert os.environ.get('GITHUB_ACTIONS') == 'true'
root = Path.cwd()
sys.path.insert(0, str(root / 'tools'))
source = root / 'tools/test_web_browser.py'
text = source.read_text(encoding='utf-8')
prefix = text.split('\ntry:\n    prevent_test_driver_style_injection()', 1)[0]
assert prefix != text
sys.argv = [
    str(source),
    'build/web-ci',
    'build/d2_old_tabs',
    'build/native-web-reference.json',
]
ns = {'__file__': str(source), '__name__': '_d2_old_tabs'}
exec(compile(prefix, str(source), 'exec'), ns)
from copy import deepcopy
from nte_gear_optimizer_app.inventory_canonical import seal
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog

out = ns['out']
observations = []
failure = None
try:
    example = json.loads((ns['fixtures'] / 'one.json').read_bytes())['records'][0]
    paths = []
    for number in [1, 2]:
        record = deepcopy(example)
        record['id'] = f'0000000{number}-0000-4000-8000-000000000099'
        record = seal(record)
        with tempfile.TemporaryDirectory() as folder:
            store = InventoryStore(
                folder, load_extended_catalog(), ns['metadata']['app_version']
            )
            store.commit(records=[record])
            payload = store.export()[0]
        p = out / f'inventory_{number}.json'
        p.write_bytes(payload)
        paths.append(p)
    with ns['sync_playwright']() as pw:
        for browser_name in ['chromium', 'webkit']:
            browser = getattr(pw, browser_name).launch()
            context = browser.new_context(has_touch=True)
            a, b = context.new_page(), context.new_page()
            for page in [a, b]:
                page.goto(ns['origin'] + '/')
                ns['ready'](page)
            for page, name in [(a, 'D2_TAB_A'), (b, 'D2_TAB_B')]:
                page.locator('#library').click()
                page.once('dialog', lambda dialog, n=name: dialog.accept(n))
                page.get_by_role(
                    'button', name='Aktuellen Vergleich benennen', exact=True
                ).click()
                page.evaluate('async()=>await window.__nte_idle()')
            a.reload()
            ns['ready'](a)
            names = a.evaluate('window.__nte_state().storage.named.map(x=>x.name)')
            observations.append(
                {
                    'browser': browser_name,
                    'case': 'comparisons',
                    'lost_A': 'D2_TAB_A' not in names,
                    'B_present': 'D2_TAB_B' in names,
                }
            )
            context.close()
            context = browser.new_context(has_touch=True)
            a, b = context.new_page(), context.new_page()
            for page in [a, b]:
                page.goto(ns['origin'] + '/')
                ns['ready'](page)
            for page, path in [(a, paths[0]), (b, paths[1])]:
                page.locator('#library').click()
                page.get_by_role(
                    'button', name='Inventar importieren', exact=True
                ).click()
                page.locator('#library-body input[type=file]').set_input_files(
                    str(path)
                )
                page.locator('.import-summary').wait_for(timeout=120000)
                page.evaluate('async()=>await window.__nte_idle()')
            a.reload()
            ns['ready'](a)
            files = json.loads(
                a.evaluate(
                    "async()=>{const io=await import('./database.js');const db=await io.openDatabase();const files=await io.readFiles(db);db.close();return JSON.stringify(files);} "
                )
            )
            joined = '\n'.join(files.values())
            observations.append(
                {
                    'browser': browser_name,
                    'case': 'inventory',
                    'lost_A': example['id'] not in joined
                    and '00000001-0000-4000-8000-000000000099' not in joined,
                    'B_present': '00000002-0000-4000-8000-000000000099' in joined,
                }
            )
            a.screenshot(path=str(out / (browser_name + '_two_tabs.png')))
            context.close()
            browser.close()
except Exception:
    failure = traceback.format_exc()
finally:
    result = {
        'status': 'PROBE_FAILED'
        if failure
        else (
            'PASS_EXPECTED_W01_DATA_LOSS'
            if all(x['lost_A'] and x['B_present'] for x in observations)
            else 'W01_NOT_REPRODUCED'
        ),
        'observations': observations,
        'failure': failure,
    }
    (out / 'W01_COUNTERPROBE.json').write_text(
        json.dumps(result, indent=2) + '\n', encoding='utf-8', newline='\n'
    )
    ns['server'].shutdown()
assert not failure, failure
