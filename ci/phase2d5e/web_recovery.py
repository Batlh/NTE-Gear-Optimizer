"""Hosted real Worker/UI/IndexedDB durable-save regression; faults only in CI."""

from pathlib import Path
import hashlib, json, os, sys, traceback

assert os.environ.get('GITHUB_ACTIONS') == 'true'
ROOT = Path.cwd()
site, out, reference = map(Path, sys.argv[1:])
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tools')]
source = ROOT / 'tools/test_web_browser.py'
prefix = source.read_text(encoding='utf-8').split(
    '\ntry:\n    prevent_test_driver_style_injection()', 1
)[0]
sys.argv = [str(source), str(site), str(out), str(reference)]
ns = {'__file__': str(source), '__name__': '_e02_io_helpers'}
exec(compile(prefix, str(source), 'exec'), ns)
ns['prevent_test_driver_style_injection']()


def rpc(page, **msg):
    return page.evaluate('async m=>await window.__nte_rpc(m)', msg)


def database(page):
    return page.evaluate(
        "async()=>{const io=await import('./database.js');const db=await io.openDatabase();try{return await io.readSnapshot(db);}finally{db.close();}}"
    )


def visible_state(page):
    return page.evaluate(
        "()=>{const s=window.__nte_state();return Object.fromEntries(['character_id','ark_id','profile_id','step','current','x','y','ark_level','white_panel_base'].map(k=>[k,s[k]]));}"
    )


rows = []
with ns['sync_playwright']() as pw:
    for engine in ('chromium', 'webkit'):
        browser = getattr(pw, engine).launch()
        for fault in ('quota', 'abort', 'stale_tab'):
            context = browser.new_context(
                viewport={'width': 390, 'height': 844}, has_touch=True
            )
            page = context.new_page()
            page.set_default_timeout(20000)
            evidence = {'browser': engine, 'fault': fault}
            try:
                page.goto(ns['origin'] + '/')
                ns['ready'](page)
                rpc(page, op='choose', field='character', value='AKANE')
                rpc(page, op='property', field='ark_level', value='80')
                rpc(
                    page, op='value', group='current', field='ScaleDirect', value='2560'
                )
                page.reload()
                ns['ready'](page)
                before_state = visible_state(page)
                if fault == 'stale_tab':
                    other = context.new_page()
                    other.goto(ns['origin'] + '/')
                    ns['ready'](other)
                    rpc(other, op='store_named', name='Synthetic other tab')
                before = database(page)
                page.locator('#library').click()
                page.get_by_role('button', name='Neuer Vergleich', exact=True).click()
                page.get_by_role(
                    'button', name='Speichern und neu beginnen', exact=True
                ).wait_for()
                if fault != 'stale_tab':
                    page.evaluate(
                        """mode=>{window.__e02_fault=mode;const original=IDBObjectStore.prototype.put;
                    IDBObjectStore.prototype.put=function(...args){if(this.name==='files'&&window.__e02_fault){
                    if(window.__e02_fault==='quota')throw new DOMException('Synthetic quota failure','QuotaExceededError');
                    const r=original.apply(this,args);this.transaction.abort();return r;}return original.apply(this,args);};}""",
                        fault,
                    )
                page.once(
                    'dialog', lambda dialog: dialog.accept('Synthetic recovery draft')
                )
                page.get_by_role(
                    'button', name='Speichern und neu beginnen', exact=True
                ).click()
                page.evaluate('async()=>await window.__nte_idle()')
                page.wait_for_timeout(200)
                after_state = visible_state(page)
                after = database(page)
                message = (
                    page.locator('#library-notice').inner_text()
                    + ' '
                    + page.locator('#storage-status').inner_text()
                )
                choices = [
                    label
                    for label in (
                        'Als JSON sichern',
                        'Trotzdem neu beginnen',
                        'Abbrechen',
                    )
                    if page.get_by_role('button', name=label, exact=True).is_visible()
                ]
                evidence.update(
                    before_state=before_state,
                    after_state=after_state,
                    database_before=before,
                    database_after=after,
                    message=message,
                    choices=choices,
                )
                problems = []
                if before_state != after_state:
                    problems.append('draft_lost_or_changed')
                if before != after:
                    problems.append('durable_bytes_changed')
                if 'Nicht gespeichert. Deine Eingaben sind noch da.' not in message:
                    problems.append('missing_failure_message')
                if len(choices) != 3:
                    problems.append('missing_recovery_choices')
                if 'Der vorherige Vergleich ist gespeichert' in message:
                    problems.append('false_success')
                reopened = context.new_page()
                reopened.goto(ns['origin'] + '/')
                ns['ready'](reopened)
                if database(reopened) != before:
                    problems.append('reopen_durable_bytes_changed')
                evidence.update(
                    problems=problems,
                    status='FAIL' if problems else 'PASS',
                    reopened_database=database(reopened),
                )
                page.screenshot(path=str(out / f'{engine}_{fault}.png'), full_page=True)
            except Exception as error:
                evidence.update(
                    status='TEST_ERROR', error=str(error), stack=traceback.format_exc()
                )
            rows.append(evidence)
            context.close()
        browser.close()
proof = {
    'test_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest().upper(),
    'metadata': ns['metadata'],
    'cases': rows,
    'failed': sum(r['status'] != 'PASS' for r in rows),
}
(out / 'RESULT.json').write_text(
    json.dumps(proof, ensure_ascii=False, indent=2) + '\n',
    encoding='utf-8',
    newline='\n',
)
ns['server'].shutdown()
print(
    [
        (r['browser'], r['fault'], r['status'], r.get('problems', r.get('error')))
        for r in rows
    ]
)
sys.exit(bool(proof['failed']))
