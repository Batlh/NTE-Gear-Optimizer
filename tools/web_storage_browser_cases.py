"""CI-only browser I/O cases; native Python remains the format oracle."""

import json, time, hashlib, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src')]
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog


def open_menu(page):
    if page.locator('#library-dialog').is_visible():
        page.locator('#close-library').tap()
    page.locator('#library').tap()


def start_import(page, path):
    open_menu(page)
    page.get_by_role('button', name='Inventar importieren', exact=True).tap()
    page.locator('#library-body input[type=file]').set_input_files(str(path))


def dump_database(page):
    return page.evaluate(
        "async()=>{const io=await import('./database.js');const db=await io.openDatabase();const files=await io.readFiles(db);db.close();return JSON.stringify(Object.fromEntries(Object.entries(files).sort(([a],[b])=>a.localeCompare(b))));}"
    )


def new_views(page, label, out, fixtures, until, audit):
    start_import(page, fixtures / 'one.json')
    page.locator('.import-summary').wait_for(state='visible', timeout=120000)
    assert (
        page.locator('#library-dialog')
        .get_by_role('button', name='Schließen', exact=True)
        .count()
        == 1
    )
    assert page.evaluate('window.__nte_state().storage.inventory_count') == 1
    page.screenshot(
        path=str(out / (label + '_import_result.png')), full_page=True, caret='initial'
    )
    audit(page)
    open_menu(page)
    page.get_by_role('button', name='Inventar', exact=True).tap()
    page.locator('.inventory-row button').first.wait_for(state='visible')
    assert page.locator('.inventory-row button').count() == 1
    page.screenshot(
        path=str(out / (label + '_inventory.png')), full_page=True, caret='initial'
    )
    audit(page)
    start_import(page, fixtures / 'conflict.json')
    until(
        page,
        "document.getElementById('library-title').textContent==='Gleiche ID, anderer Inhalt'",
    )
    assert (
        page.locator('#library-dialog')
        .get_by_role('button', name='Schließen', exact=True)
        .count()
        == 0
    )
    assert page.get_by_role('button', name='Import abbrechen', exact=True).count() == 1
    page.screenshot(
        path=str(out / (label + '_conflict.png')), full_page=True, caret='initial'
    )
    audit(page)
    page.get_by_role('button', name='Als eigene Kopie übernehmen', exact=True).tap()
    page.locator('.import-summary').wait_for(state='visible', timeout=120000)
    assert (
        page.locator('#library-dialog')
        .get_by_role('button', name='Schließen', exact=True)
        .count()
        == 1
    )
    assert page.evaluate('window.__nte_state().storage.inventory_count') == 2
    open_menu(page)
    page.get_by_role('button', name='Inventar', exact=True).tap()
    page.locator('.inventory-row button').first.tap()
    page.get_by_role('button', name='Archivieren', exact=True).tap()
    page.evaluate('async()=>await window.__nte_idle()')
    assert not page.locator('#library-notice').inner_text(), page.locator(
        '#library-notice'
    ).inner_text()
    page.get_by_role('button', name='Archiv anzeigen', exact=True).tap()
    page.locator('.inventory-row button').first.wait_for(state='visible')
    page.screenshot(
        path=str(out / (label + '_archive.png')), full_page=True, caret='initial'
    )
    audit(page)
    page.locator('.inventory-row button').first.tap()
    page.get_by_role('button', name='Wiederherstellen', exact=True).tap()
    # Verify a real UI takeover touches only the selected piece, never totals.
    page.locator('#close-library').tap()
    page.locator('#back').tap()
    until(page, 'window.__nte_state().step===2')
    before = page.evaluate('JSON.stringify(window.__nte_state().current)')
    page.get_by_role('button', name='Neues Teil – aus Inventar', exact=True).tap()
    page.locator('.inventory-row button').first.tap()
    page.get_by_role('button', name='Nur dieses Teil übernehmen', exact=True).tap()
    until(page, "!document.getElementById('library-dialog').open")
    assert page.evaluate('JSON.stringify(window.__nte_state().current)') == before
    assert (
        page.evaluate('window.__nte_state().storage.references.y')
        == 'Inventar-Schnappschuss unverändert'
    )

    # Actual form validation/new/edit: bad integer stays local, unknown is explicit.
    open_menu(page)
    page.get_by_role('button', name='Inventar', exact=True).tap()
    page.get_by_role('button', name='Neues Stück', exact=True).tap()
    level = page.get_by_label('Verstärkungsstufe', exact=True)
    level.fill('80,8')
    level.press('Tab')
    until(
        page,
        "document.getElementById('library-body').textContent.includes('ganze Zahl')",
    )
    page.get_by_role('button', name='Stück speichern', exact=True).tap()
    until(
        page,
        "document.getElementById('library-notice').textContent.includes('Ungültige Eingabe')",
    )
    assert page.evaluate('window.__nte_state().storage.inventory_count') == 2
    page.get_by_role('button', name='Verstärkungsstufe unbekannt', exact=True).tap()
    page.get_by_role('button', name='Stück speichern', exact=True).tap()
    until(page, 'window.__nte_state().storage.inventory_count===3')
    page.locator('.inventory-row button').last.tap()
    page.get_by_role('button', name='Bearbeiten', exact=True).tap()
    value = page.get_by_label('Hauptwert ANG', exact=True)
    value.fill('12,5')
    value.press('Tab')
    page.get_by_role('button', name='Stück speichern', exact=True).tap()
    until(
        page,
        "document.getElementById('inventory-list') && document.getElementById('inventory-list').textContent.includes('12,5')",
    )
    page.locator('#close-library').tap()


def full_storage(
    browser,
    browser_name,
    origin,
    out,
    fixtures,
    ready,
    until,
    listen,
    results,
    measurements,
    metadata,
):
    errors = []
    context = browser.new_context(
        viewport={'width': 390, 'height': 844},
        has_touch=True,
        is_mobile=True,
        accept_downloads=True,
    )
    listen(context, browser_name + '_storage', errors)
    page = context.new_page()
    page.goto(origin + '/')
    ready(page)
    # Same255 native tests, through the real worker and original byte-identical Python.
    report = page.evaluate("async()=>await window.__nte_rpc({op:'storage_parity'})")
    (out / (browser_name + '_storage_worker.json')).write_text(
        report, encoding='utf-8', newline='\n'
    )
    expected = (site_reference(out)).read_text(encoding='utf-8')
    assert report == expected, '2C native/worker report mismatch'
    parsed = json.loads(report)
    assert parsed['exit_code'] == 0 and not parsed['failed'] and not parsed['skipped']
    results.append(
        {
            'case': browser_name,
            'kind': 'NATIVE_2C_WORKER_PARITY',
            'status': 'PASS',
            'passed': len(parsed['passed']),
            'byte_equal': True,
        }
    )
    # Real named-comparison controls and durable reload.
    open_menu(page)
    page.once('dialog', lambda dialog: dialog.accept('Browservergleich'))
    page.get_by_role('button', name='Aktuellen Vergleich benennen', exact=True).tap()
    until(page, 'window.__nte_state().storage.named.length===1')
    page.locator('#close-library').tap()
    page.reload()
    ready(page)
    assert (
        page.evaluate('window.__nte_state().storage.named[0].name')
        == 'Browservergleich'
    )
    open_menu(page)
    page.get_by_role('button', name='Gespeicherte Vergleiche', exact=True).tap()
    page.once('dialog', lambda dialog: dialog.accept('Umbenannt'))
    page.get_by_role('button', name='Umbenennen', exact=True).tap()
    until(page, "window.__nte_state().storage.named[0].name==='Umbenannt'")
    page.get_by_role('button', name='Laden', exact=True).tap()
    until(page, "!document.getElementById('library-dialog').open")
    open_menu(page)
    page.get_by_role('button', name='Gespeicherte Vergleiche', exact=True).tap()
    page.once('dialog', lambda dialog: dialog.accept())
    page.get_by_role('button', name='Löschen', exact=True).tap()
    until(page, 'window.__nte_state().storage.named.length===0')
    page.locator('#close-library').tap()
    before = dump_database(page)
    start_import(page, fixtures / 'app_export_2000.json')
    until(
        page,
        "!document.getElementById('cancel-import').hidden && document.getElementById('import-progress').value>0 && document.getElementById('import-progress').value<95",
    )
    page.locator('#cancel-import').tap()
    until(
        page,
        "document.getElementById('library-title').textContent==='Import abgebrochen'",
    )
    ready(page)
    assert dump_database(page) == before
    assert page.evaluate('window.__nte_state().storage.inventory_count') == 0
    started = time.perf_counter()
    start_import(page, fixtures / 'app_export_2000.json')
    page.locator('.import-summary').wait_for(state='visible', timeout=300000)
    duration = 1000 * (time.perf_counter() - started)
    assert page.evaluate('window.__nte_state().storage.inventory_count') == 2000
    progress = page.evaluate('window.__nte_state().payload.progress')
    assert progress['record_validations'] == 2000, progress
    percentages = [row['progress_percent'] for row in progress['progress_history']]
    assert percentages == sorted(percentages)
    measurements.append(
        {
            'case': browser_name,
            'kind': 'import_2000_ms',
            'ms': duration,
            'target_ms': 15000 if browser_name == 'chromium' else None,
            'status': 'PASS'
            if browser_name == 'chromium' and duration <= 15000
            else 'OPEN'
            if browser_name == 'chromium'
            else 'MEASURED',
            'progress': progress,
        }
    )
    before = dump_database(page)
    # Count actual browser writes; identical inventory reimport must submit none.
    page.evaluate(
        '()=>{window.__nte_puts=0;const original=IDBObjectStore.prototype.put;IDBObjectStore.prototype.put=function(...args){window.__nte_puts++;return original.apply(this,args)}}'
    )
    start_import(page, fixtures / 'app_export_2000.json')
    page.locator('.import-summary').wait_for(state='visible', timeout=300000)
    assert '2000 übersprungen' in page.locator('.import-summary').inner_text()
    assert page.evaluate('window.__nte_puts') == 0
    assert dump_database(page) == before
    open_menu(page)
    page.get_by_role('button', name='Inventar als JSON exportieren', exact=True).tap()
    with page.expect_download() as downloaded:
        page.get_by_role('button', name='Teil 1 von 1 herunterladen', exact=True).tap()
    path = out / (browser_name + '_web_export_2000.json')
    downloaded.value.save_as(str(path))
    assert path.read_bytes() == (fixtures / 'app_export_2000.json').read_bytes()
    native = InventoryStore(
        out / (browser_name + '_app_roundtrip'),
        load_extended_catalog(),
        metadata['app_version'],
    )
    native.apply_import(native.plan_import(path.read_bytes()), {})
    assert native.export()[0] == path.read_bytes()
    open_menu(page)
    page.get_by_role('button', name='Inventar', exact=True).tap()
    page.locator('.inventory-row button').first.wait_for(state='visible')
    frame = page.evaluate(
        "async()=>{const list=document.getElementById('inventory-list'),times=[];let last=performance.now();for(let i=0;i<60;i++){await new Promise(r=>requestAnimationFrame(r));const now=performance.now();times.push(now-last);last=now;list.scrollTop+=120;}return {frames_ms:times,pool:document.querySelectorAll('.inventory-row').length,scrollTop:list.scrollTop};}"
    )
    assert frame['pool'] < 20 and frame['scrollTop'] > 0
    (out / (browser_name + '_virtual_scroll.json')).write_text(
        json.dumps(
            {
                'scope': 'CI requestAnimationFrame programmatic scroll, not an iPhone touch-rate claim',
                **frame,
            }
        )
        + '\n',
        encoding='utf-8',
        newline='\n',
    )
    page.screenshot(
        path=str(out / (browser_name + '_inventory_2000.png')),
        full_page=True,
        caret='initial',
    )
    page.locator('#close-library').tap()
    # Atomic write abort leaves persisted bytes unchanged. Memory remains usable/exportable.
    page.evaluate(
        "async()=>await window.__nte_rpc({op:'value',group:'current',field:'ScaleDirect',value:'100'})"
    )
    before = dump_database(page)
    page.evaluate(
        '()=>{window.__nte_abort_next=true;const original=IDBObjectStore.prototype.put;IDBObjectStore.prototype.put=function(...args){const result=original.apply(this,args);if(window.__nte_abort_next){window.__nte_abort_next=false;this.transaction.abort();}return result;}}'
    )
    page.evaluate(
        "async()=>await window.__nte_rpc({op:'value',group:'current',field:'ScaleDirect',value:'999'})"
    )
    assert dump_database(page) == before
    page.reload()
    ready(page)
    assert page.evaluate('window.__nte_state().current.ScaleDirect') == '100'
    # Browser quota failure is independent of valid calculation and export.
    page.evaluate(
        "()=>{window.__nte_quota_next=true;const original=IDBObjectStore.prototype.put;IDBObjectStore.prototype.put=function(...args){if(window.__nte_quota_next){window.__nte_quota_next=false;throw new DOMException('CI quota full','QuotaExceededError');}return original.apply(this,args);}}"
    )
    rejected = page.evaluate(
        "async()=>{try{await window.__nte_rpc({op:'store_named',name:'Quota-Sicherung'});return false;}catch(error){return error.storage_failure===true;}}"
    )
    assert rejected and dump_database(page) == before
    assert page.locator('#next').is_enabled()
    exported = page.evaluate(
        "async()=>await window.__nte_rpc({op:'store_recovery_export',name:'Quota-Sicherung'})"
    )
    recovered = json.loads(exported['payload']['files'][0])['records'][0]
    assert recovered['name'] == 'Quota-Sicherung'
    assert recovered['state']['current']['ScaleDirect'] == '100'
    assert not any(
        row['name'] == 'Quota-Sicherung'
        for row in page.evaluate('window.__nte_state().storage.named')
    )
    assert not errors, errors
    results.append(
        {
            'case': browser_name,
            'kind': 'STORAGE_CANCEL_ATOMIC_QUOTA_NOOP_APP_ROUNDTRIP_2000',
            'status': 'PASS',
            'inventory_export_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
        }
    )
    context.close()
    context = browser.new_context(
        viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True
    )
    context.add_init_script(
        "Object.defineProperty(window,'indexedDB',{get(){throw new DOMException('CI unavailable','SecurityError')}})"
    )
    errors = []
    listen(context, browser_name + '_missing_idb', errors)
    page = context.new_page()
    page.goto(origin + '/')
    ready(page)
    assert (
        'Lokaler Speicher nicht verfügbar'
        in page.locator('#storage-status').inner_text()
    )
    assert page.locator('#next').is_enabled()
    rejected = page.evaluate(
        "async()=>{try{await window.__nte_rpc({op:'store_named',name:'Nur im Speicher'});return false;}catch(error){return error.storage_failure===true;}}"
    )
    assert rejected and page.locator('#next').is_enabled()
    confirmed = page.evaluate(
        "async()=>await window.__nte_rpc({op:'store_export',type:'comparisons'})"
    )
    assert json.loads(confirmed['payload']['files'][0])['records'] == []
    exported = page.evaluate(
        "async()=>await window.__nte_rpc({op:'store_recovery_export',name:'Nur im Speicher'})"
    )
    assert (
        json.loads(exported['payload']['files'][0])['records'][0]['name']
        == 'Nur im Speicher'
    )
    assert not errors, errors
    context.close()


def site_reference(out):
    return out.parent / 'native-storage-reference.json'
