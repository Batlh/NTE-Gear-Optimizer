"""CI-only real change -> Worker -> IndexedDB timing, unchanged 2D-2 baseline."""

import os, sys, json, time, statistics, traceback
from pathlib import Path

assert os.environ.get('GITHUB_ACTIONS') == 'true'
r = Path.cwd()
sys.path[:0] = [str(r / 'tools'), str(r / 'src')]
source = r / 'tools/test_web_browser.py'
raw = source.read_text(encoding='utf-8')
prefix = raw.split('\ntry:\n    prevent_test_driver_style_injection()', 1)[0]
assert prefix != raw
sys.argv = [
    str(source),
    'build/web-ci',
    'build/d3_baseline_timing',
    'build/native-web-reference.json',
]
ns = {'__file__': str(source), '__name__': '_d3_timing'}
exec(compile(prefix, str(source), 'exec'), ns)
from d1_prepare_fixture import prepare
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog

all_data = ns['out'] / 'source2000'
all_data.mkdir()
prepare(all_data)
native = InventoryStore(
    all_data, load_extended_catalog(), ns['metadata']['app_version']
)
native.load()
assert len(native.records) == 2000
results = []
failure = None
try:
    with ns['sync_playwright']() as pw:
        for browser_name in ['chromium', 'webkit']:
            browser = getattr(pw, browser_name).launch()
            for count in [100, 700, 2000]:
                folder = ns['out'] / f'input_{count}_{browser_name}'
                folder.mkdir()
                store = InventoryStore(
                    folder, load_extended_catalog(), ns['metadata']['app_version']
                )
                store.commit(records=native.records[:count])
                files = {
                    p.relative_to(folder).as_posix(): p.read_text(encoding='utf-8')
                    for p in folder.rglob('*')
                    if p.is_file()
                }
                context = browser.new_context(viewport={'width': 1280, 'height': 800})
                page = context.new_page()
                page.goto(ns['origin'] + '/')
                ns['ready'](page)
                page.evaluate(
                    "async files=>{const io=await import('./database.js');const db=await io.openDatabase();await io.writeFiles(db,{files,removed:[],expected:{}});db.close();}",
                    files,
                )
                page.reload()
                ns['ready'](page)
                page.evaluate(
                    "async()=>{await window.__nte_rpc({op:'override',field:'ProfileType',value:'DAMAGE'});await window.__nte_rpc({op:'override',field:'ScalingStat',value:'ANG'});}"
                )
                page.locator('#next').click()
                page.locator('input[data-group=current]').first.wait_for()
                samples = []
                for i in range(22):
                    elapsed = page.evaluate(
                        "async value=>{const input=document.querySelector('input[data-group=current]');const start=performance.now();input.value=String(value);input.dispatchEvent(new Event('input',{bubbles:true}));input.dispatchEvent(new Event('change',{bubbles:true}));await window.__nte_idle();return performance.now()-start;}",
                        1000 + i,
                    )
                    if i >= 2:
                        samples.append(elapsed)
                results.append(
                    {
                        'browser': browser_name,
                        'inventory_count': count,
                        'case': 'numeric_change_durable_worker_idb',
                        'samples_ms': samples,
                        'median_ms': statistics.median(samples),
                        'scope': '20 actual DOM change -> existing RPC/Worker -> IndexedDB ACK; warmups excluded; no target assertion on old baseline',
                    }
                )
                page.screenshot(path=str(ns['out'] / f'{browser_name}_{count}.png'))
                context.close()
            browser.close()
except BaseException:
    failure = traceback.format_exc()
    raise
finally:
    with (ns['out'] / 'BASELINE_TIMING.json').open(
        'w', encoding='utf-8', newline='\n'
    ) as f:
        f.write(
            json.dumps(
                {
                    'status': 'FAIL' if failure else 'MEASURED',
                    'failure': failure,
                    'results': results,
                    'commit': ns['metadata']['commit'],
                },
                indent=2,
            )
            + '\n'
        )
    ns['server'].shutdown() if 'server' in ns else None
