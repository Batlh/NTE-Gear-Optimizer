"""CI-only real change -> Worker -> IndexedDB timing, current 2D-3 plus atomic revision and responsive console probes."""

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
    'build/d3_current_web',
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
            # Actual rendered guide cards, in addition to the source/worker checks.
            import re

            for character, label in [
                ('AKANE', 'Akane Rin'),
                ('ZERO', 'Zero'),
                ('NITSA', 'Nitsa'),
            ]:
                guide_context = browser.new_context(
                    viewport={'width': 390, 'height': 844}
                )
                guide_page = guide_context.new_page()
                guide_page.goto(ns['origin'] + '/')
                ns['ready'](guide_page)
                guide_page.get_by_role('button', name=re.compile('^Charakter:')).click()
                guide_page.locator('#search').fill(label)
                guide_page.locator('#options button').filter(
                    has_text=label
                ).first.click()
                ns['until'](
                    guide_page,
                    'window.__nte_state().character_id===' + json.dumps(character),
                )
                guide_page.evaluate(
                    "async()=>{await window.__nte_rpc({op:'choose',field:'profile',value:null});await window.__nte_rpc({op:'override',field:'ProfileType',value:'DAMAGE'});await window.__nte_rpc({op:'override',field:'ScalingStat',value:'ANG'});}"
                )
                for step in [1, 2, 3]:
                    guide_page.locator('#next').click()
                    ns['until'](guide_page, f'window.__nte_state().step==={step}')
                text = guide_page.locator('#content').inner_text()
                assert (
                    'Prydwen' in text
                    and '25.12.2026' in text
                    and guide_page.locator('#guide-card table').count() >= 1
                )
                assert 'STAT_' not in text and 'BUILD_' not in text
                notice = guide_page.evaluate(
                    'window.__nte_state().guide_table.branch_notice'
                )
                assert not notice or notice in text
                guide_page.screenshot(
                    path=str(ns['out'] / f'{browser_name}_guide_{character}.png'),
                    full_page=True,
                )
                results.append(
                    {
                        'browser': browser_name,
                        'case': 'guide_card_rendered',
                        'character': character,
                        'result': 'PASS',
                    }
                )
                guide_context.close()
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
                if count == 100:
                    import re

                    page.get_by_role('button', name=re.compile('^Ark:')).click()
                    page.locator('#search').fill('e8=Q#')
                    page.locator('#options button').filter(
                        has_text='e8=Q#'
                    ).first.click()
                    ns['until'](
                        page, "window.__nte_state().ark_id==='ARK_E8_Q'", timeout=30000
                    )
                    page.screenshot(
                        path=str(ns['out'] / f'{browser_name}_e8_literal_selection.png')
                    )
                    results.append(
                        {
                            'browser': browser_name,
                            'case': 'e8_literal_search_and_selection',
                            'result': 'PASS',
                        }
                    )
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
                        'target_ms': 50,
                        'target_result': 'PASS'
                        if statistics.median(samples) <= 50
                        else 'OPEN',
                        'scope': '20 actual DOM changes through Worker and durable IndexedDB ACK',
                    }
                )
                page.screenshot(path=str(ns['out'] / f'{browser_name}_{count}.png'))
                # Revision is checked and advanced in the very same transaction.
                revision_cases = page.evaluate("""async()=>{
                  const io=await import('./database.js'),a=await io.openDatabase(),b=await io.openDatabase();const cases=[];
                  for(const file of ['comparisons.json','console_plans.json','inventory/current.json']){
                    const snapshot=await io.readSnapshot(a);let next=await io.writeFiles(a,{files:{[file]:'synthetic'},removed:[],expected_revision:snapshot.revision});
                    let conflict=false;try{await io.writeFiles(b,{files:{'other.json':'must not commit'},removed:[],expected_revision:snapshot.revision});}catch(e){conflict=e.code==='NTE_STALE_STORAGE';}
                    const after=await io.readSnapshot(a);if(!conflict||after.files['other.json'])throw Error('Stale-tab isolation failed');
                    await io.writeFiles(a,{files:snapshot.files,removed:Object.keys(after.files).filter(n=>!Object.hasOwn(snapshot.files,n)),expected_revision:next});cases.push({file,conflict});
                  }a.close();b.close();return cases;
                }""")
                results.append(
                    {
                        'browser': browser_name,
                        'case': 'all_domains_same_transaction_revision',
                        'result': 'PASS',
                        'rows': revision_cases,
                    }
                )
                # Restore the page's acknowledged revision after deliberate external writes.
                page.reload()
                ns['ready'](page)
                if count == 2000:
                    # Preserve the input inventory and add only the synthetic existing plan.
                    console_files = {
                        p.relative_to(all_data).as_posix(): p.read_text(
                            encoding='utf-8'
                        )
                        for p in all_data.iterdir()
                        if p.is_file() and p.name.startswith('console_plans')
                    }
                    page.evaluate(
                        "async files=>{const io=await import('./database.js'),db=await io.openDatabase(),s=await io.readSnapshot(db);await io.writeFiles(db,{files,removed:[],expected_revision:s.revision});db.close();}",
                        console_files,
                    )
                    page.reload()
                    ns['ready'](page)
                    page.locator('#library').click()
                    page.get_by_role('button', name='Konsole', exact=True).click()
                    page.locator('#console-grid').wait_for()
                    console_samples = []
                    remove_samples = []
                    for index in range(22):
                        page.locator('#console-list button').first.click()
                        page.evaluate('async()=>await window.__nte_idle()')
                        cell = page.locator('#console-grid button.console-valid').first
                        assert cell.count()
                        cell.evaluate(
                            "e=>e.addEventListener('pointerdown',()=>{window.__d3_console_start=performance.now();},{once:true})"
                        )
                        cell.click()
                        ns['until'](
                            page,
                            "document.querySelectorAll('#console-grid .console-piece').length>0",
                            timeout=30000,
                        )
                        elapsed = page.evaluate(
                            "async()=>{await window.__nte_idle();const state=await window.__nte_rpc({op:'store_console_state'});if(state.payload.plan.placements.length!==1)throw Error('Measured action did not place exactly one module');return performance.now()-window.__d3_console_start;}"
                        )
                        if index >= 2:
                            console_samples.append(elapsed)
                        occupied = page.locator('#console-grid .console-piece').first
                        occupied.evaluate(
                            "e=>e.addEventListener('keydown',()=>{window.__d3_remove_start=performance.now();},{once:true})"
                        )
                        occupied.focus()
                        occupied.press('Delete')
                        ns['until'](
                            page,
                            "document.querySelectorAll('#console-grid .console-piece').length===0",
                            timeout=30000,
                        )
                        removed_ms = page.evaluate(
                            "async()=>{await window.__nte_idle();const state=await window.__nte_rpc({op:'store_console_state'});if(state.payload.plan.placements.length)throw Error('Remove action did not persist');return performance.now()-window.__d3_remove_start;}"
                        )
                        if index >= 2:
                            remove_samples.append(removed_ms)
                        # Reopen through the actual menu; do not retain an obsolete presentation.
                        page.locator('#close-library').click()
                        page.locator('#library').click()
                        page.get_by_role('button', name='Konsole', exact=True).click()
                    results.append(
                        {
                            'browser': browser_name,
                            'case': 'console_2000_durable_placement',
                            'samples_ms': console_samples,
                            'median_ms': statistics.median(console_samples),
                            'target_ms': 150,
                            'target_result': 'PASS'
                            if statistics.median(console_samples) <= 150
                            else 'OPEN',
                        }
                    )
                    results.append(
                        {
                            'browser': browser_name,
                            'case': 'console_2000_durable_remove',
                            'samples_ms': remove_samples,
                            'median_ms': statistics.median(remove_samples),
                            'target_ms': 150,
                            'target_result': 'PASS'
                            if statistics.median(remove_samples) <= 150
                            else 'OPEN',
                        }
                    )
                    for width, height, zoom in [
                        (412, 860, 1),
                        (1280, 800, 1),
                        (320, 640, 1),
                        (1280, 800, 2),
                    ]:
                        page.set_viewport_size({'width': width, 'height': height})
                        page.evaluate(
                            '(z)=>{document.documentElement.style.zoom="";document.documentElement.classList.toggle("zoom-double",z===2);}',
                            zoom,
                        )
                        page.wait_for_timeout(150)
                        metrics = page.evaluate(
                            """()=>{const body=document.getElementById('library-body'),board=document.getElementById('console-grid').getBoundingClientRect(),list=document.getElementById('console-list').getBoundingClientRect();return {horizontal:body.scrollWidth>body.clientWidth+1,board:board.toJSON(),list:list.toJSON(),viewport:{width:innerWidth,height:innerHeight}};}"""
                        )
                        assert not metrics['horizontal'], metrics
                        # Top-layer overflow may not affect scrollWidth. Match
                        # the full existing console regression, not just its body.
                        geometry = page.evaluate("""()=>{
                            const d=document.getElementById('library-dialog').getBoundingClientRect();
                            const body=document.getElementById('library-body');
                            const b=body.getBoundingClientRect();
                            const controls=[...body.querySelectorAll('button,select')]
                              .filter(e=>e.getClientRects().length)
                              .map(e=>e.getBoundingClientRect().toJSON());
                            return {dialog:d.toJSON(),close:document.getElementById('close-library').getBoundingClientRect().toJSON(),
                              clipped:controls.filter(r=>r.left<Math.max(0,b.left)-1||r.right>Math.min(innerWidth,b.right)+1)};
                        }""")
                        assert geometry['dialog']['left'] >= -1, geometry
                        assert geometry['dialog']['right'] <= width + 1, geometry
                        assert geometry['dialog']['top'] >= -1, geometry
                        assert geometry['dialog']['bottom'] <= height + 1, geometry
                        assert geometry['close']['top'] >= -1, geometry
                        assert geometry['close']['bottom'] <= height + 1, geometry
                        assert not geometry['clipped'], geometry
                        metrics['top_layer_geometry'] = geometry
                        if zoom == 1 and width >= 412:
                            assert (
                                metrics['board']['top'] >= 0
                                and metrics['board']['bottom'] <= height
                            ), metrics
                            assert metrics['list']['height'] >= (
                                288 if width >= 1000 else 96
                            ), metrics
                            assert (
                                metrics['list']['top'] >= 0
                                and metrics['list']['bottom'] <= height
                            ), metrics
                            if width >= 1000:
                                assert (
                                    metrics['board']['right']
                                    <= metrics['list']['left'] + 1
                                ), metrics
                        page.screenshot(
                            path=str(
                                ns['out'] / f'{browser_name}_console_{width}_{zoom}.png'
                            )
                        )
                        results.append(
                            {
                                'browser': browser_name,
                                'case': 'console_responsive',
                                'result': 'PASS',
                                'width': width,
                                'zoom': zoom,
                                'metrics': metrics,
                            }
                        )
                    page.evaluate(
                        '()=>{document.documentElement.style.zoom="";document.documentElement.classList.remove("zoom-double");}'
                    )
                    # Real file-input result view, 1000 outcomes, bounded DOM.
                    from nte_gear_optimizer_app import console_plans as C
                    from nte_gear_optimizer_app.console_transfer import encode

                    plan = json.loads(console_files['console_plans.json'])['plans'][0]
                    plans = [plan] + [
                        dict(
                            C.new_plan('AKANE', 'PRIVATE_SYNTHETIC_' + str(i)),
                            id='synthetic-' + str(i),
                        )
                        for i in range(999)
                    ]
                    fixture = ns['out'] / ('plans1000_' + browser_name + '.json')
                    fixture.write_bytes(encode(plans))
                    page.set_viewport_size({'width': 412, 'height': 860})
                    page.get_by_role('button', name='Planaktionen', exact=True).click()
                    page.get_by_role(
                        'button', name='Pläne importieren', exact=True
                    ).click()
                    started_import = time.perf_counter()
                    page.locator('#library-body input[type=file]').set_input_files(
                        str(fixture)
                    )
                    page.get_by_role(
                        'region', name='Importergebnisse', exact=True
                    ).wait_for(timeout=120000)
                    region = page.get_by_role(
                        'region', name='Importergebnisse', exact=True
                    )
                    count_widgets = region.locator('button').count()
                    assert 0 < count_widgets < 30, count_widgets
                    assert (
                        '999 übernommen' in page.locator('.import-summary').inner_text()
                    )
                    region.evaluate(
                        '(e)=>{e.scrollTop=e.scrollHeight;e.dispatchEvent(new Event("scroll"));}'
                    )
                    page.wait_for_timeout(100)
                    assert 'synthetic_998' in region.inner_text().lower()
                    page.screenshot(
                        path=str(ns['out'] / f'{browser_name}_plans1000.png')
                    )
                    results.append(
                        {
                            'browser': browser_name,
                            'case': 'plans1000_virtual_results',
                            'result': 'PASS',
                            'rows': 1000,
                            'pooled_widgets': count_widgets,
                            'duration_ms': (time.perf_counter() - started_import)
                            * 1000,
                        }
                    )

                context.close()
            migration = browser.new_context(viewport={'width': 1280, 'height': 800})
            legacy = migration.new_page()
            legacy.goto(ns['origin'] + '/licenses/MIT.txt')
            legacy_files = {'legacy-sentinel.json': '{"unchanged":"Ä – ß"}'}
            migration_result = legacy.evaluate(
                """async files=>{const io=await import('/database.js');await new Promise((resolve,reject)=>{const request=indexedDB.open(io.databaseName,1);request.onupgradeneeded=()=>request.result.createObjectStore('files',{keyPath:'name'});request.onerror=()=>reject(request.error);request.onsuccess=()=>{const db=request.result,tx=db.transaction('files','readwrite');for(const [name,text]of Object.entries(files))tx.objectStore('files').put({name,text});tx.oncomplete=()=>{db.close();resolve();};};});const db=await io.openDatabase(),before=await io.readSnapshot(db);if(JSON.stringify(before.files)!==JSON.stringify(files)||before.revision!==null)throw Error('Legacy files changed during upgrade');const next=await io.writeFiles(db,{files:{'new.json':'synthetic'},removed:[],expected_revision:null});let stale=false;try{await io.writeFiles(db,{files:{'bad.json':'must not commit'},removed:[],expected_revision:null});}catch(e){stale=e.code==='NTE_STALE_STORAGE';}const after=await io.readSnapshot(db);db.close();if(!stale||after.files['bad.json']||after.files['legacy-sentinel.json']!==files['legacy-sentinel.json'])throw Error('Legacy first write not protected');return {files_preserved:true,first_write_protected:true};}""",
                legacy_files,
            )
            results.append(
                {
                    'browser': browser_name,
                    'case': 'legacy_idb_v1_without_revision',
                    'result': 'PASS',
                    'details': migration_result,
                }
            )
            migration.close()
            browser.close()
except BaseException:
    failure = traceback.format_exc()
    raise
finally:
    with (ns['out'] / 'CURRENT_TIMING.json').open(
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
