"""Sixteen E02 cases through real hosted UI, Worker and IndexedDB."""

from pathlib import Path
from copy import deepcopy
import hashlib, json, os, sys, tempfile, traceback

assert os.environ.get('GITHUB_ACTIONS') == 'true'
source = Path('ci/phase2d5e/web_recovery.py').resolve()
raw = source.read_text(encoding='utf-8').split('\nrows = []')[0]
ns = {'__file__': str(source), '__name__': '_e02_full_helpers'}
exec(compile(raw, str(source), 'exec'), ns)
out = ns['out']
rpc = ns['rpc']
database = ns['database']
view = ns['visible_state']
ready = ns['ns']['ready']
origin = ns['ns']['origin']
from nte_gear_optimizer_app import comparison_storage as S
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog


def open_menu(page):
    if page.locator('#library-dialog').is_visible():
        page.locator('#close-library').click()
    page.locator('#library').click()


def choose_new(page):
    open_menu(page)
    page.get_by_role('button', name='Neuer Vergleich', exact=True).click()


def settle(page):
    page.evaluate('async()=>await window.__nte_idle().catch(()=>{})')
    page.evaluate(
        '()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))'
    )


def named(page, name='Synthetic target', accept=True, new=True):
    dialogs = []

    def answer(d):
        dialogs.append(d.type)
        if d.type == 'prompt':
            d.accept(name)
        elif accept:
            d.accept()
        else:
            d.dismiss()

    page.on('dialog', answer)
    try:
        if new:
            choose_new(page)
            page.get_by_role(
                'button', name='Speichern und neu beginnen', exact=True
            ).click()
        else:
            open_menu(page)
            page.get_by_role(
                'button', name='Aktuellen Vergleich benennen', exact=True
            ).click()
        settle(page)
    finally:
        page.remove_listener('dialog', answer)
    return dialogs


def fault(page, mode):
    page.evaluate(
        """mode=>{window.__e02_fault=mode;
      if(window.__e02_original_put)return;
      window.__e02_original_put=IDBObjectStore.prototype.put;
      IDBObjectStore.prototype.put=function(...a){
        const mode=window.__e02_fault,v=a[0];
        if(this.name==='files'&&v?.name==='comparisons.json'&&mode){
          const doc=JSON.parse(v.text),reset=doc.current?.state?.character_id===null;
          if(mode!=='reset'||reset){
            window.__e02_intercepted={mode,reset};
            if(mode==='quota')throw new DOMException('Synthetic quota failure','QuotaExceededError');
            const result=window.__e02_original_put.apply(this,a);this.transaction.abort();return result;
          }
        }return window.__e02_original_put.apply(this,a);
      };}""",
        mode,
    )


def doc(snapshot):
    return json.loads(snapshot['files']['comparisons.json'])


def draft(page):
    # Read the acknowledged autosave directly; ordinary native export contains
    # named comparisons only, never the active autosave.
    return doc(database(page))['current']


def prime(page, rich=False):
    page.goto(origin + '/')
    ready(page)
    for msg in [
        dict(op='choose', field='character', value='AKANE'),
        dict(op='choose', field='ark', value='ARK_E8_Q'),
        dict(op='property', field='ark_level', value='80'),
        dict(op='override', field='ProfileType', value='DAMAGE'),
        dict(op='override', field='ScalingStat', value='ANG'),
        dict(op='value', group='current', field='ScaleDirect', value='2560'),
        dict(op='value', group='x', field='ScaleDirect', value='10'),
        dict(op='value', group='y', field='ScaleDirect', value='20'),
        dict(op='next'),
        dict(op='next'),
    ]:
        rpc(page, **msg)
    if rich:
        payload = (ns['ns']['fixtures'] / 'one.json').read_text(encoding='utf-8')
        rpc(page, op='store_import', type='inventory', text=payload)
        item = json.loads(payload)['records'][0]
        rpc(page, op='store_take', id=item['id'], slot='y')
        current = draft(page)
        record = deepcopy(current)
        record['id'] = '123456781234423482341234567890ab'
        record['name'] = 'Synthetic older origin'
        record['data_stamp']['package_id'] = 'SYNTHETIC_OLD_STAMP'
        record = S.seal(record)
        envelope = S.envelope(
            [record], record['data_stamp'], ns['ns']['metadata']['app_version']
        )
        rpc(
            page,
            op='store_import',
            type='comparisons',
            text=S.canonical(envelope).decode('utf-8'),
        )
        state = rpc(page, op='state')
        identifier = next(
            r['id']
            for r in state['storage']['named']
            if r['name'] == 'Synthetic older origin'
        )
        rpc(page, op='store_load_named', id=identifier)
        rpc(page, op='value', group='current', field='ScaleDirect', value='2561')
    page.reload()
    ready(page)
    return view(page), database(page), draft(page)


def unchanged(page, before_state, before_db):
    assert view(page) == before_state, (view(page), before_state)
    assert database(page) == before_db


def recover_visible(page):
    assert (
        'Nicht gespeichert. Deine Eingaben sind noch da.'
        in page.locator('#library-notice').inner_text()
    )
    for label in ('Als JSON sichern', 'Trotzdem neu beginnen', 'Abbrechen'):
        assert page.get_by_role('button', name=label, exact=True).is_visible()
    assert (
        'Der vorherige Vergleich ist gespeichert'
        not in page.locator('#storage-status').inner_text()
    )


selected_cases = [
    int(value)
    for value in os.environ.get(
        'NTE_E02_CASES', ','.join(str(i) for i in range(1, 17))
    ).split(',')
]
assert (
    selected_cases
    and len(set(selected_cases)) == len(selected_cases)
    and all(1 <= i <= 16 for i in selected_cases)
)
results = []
with ns['ns']['sync_playwright']() as pw:
    for engine in ('chromium', 'webkit'):
        browser = getattr(pw, engine).launch()
        for case in selected_cases:
            context = browser.new_context(
                viewport={'width': 390, 'height': 844}, has_touch=True
            )
            page = context.new_page()
            page.set_default_timeout(12000)
            row = {'browser': engine, 'case': f'E02_{case:02}'}
            try:
                before_state, before_db, before_record = prime(
                    page, rich=case in (1, 10, 12, 14)
                )
                if case == 1:
                    named(page)
                    after = database(page)
                    saved = next(
                        r
                        for r in doc(after)['records']
                        if r['name'] == 'Synthetic target'
                    )
                    for key in ('state', 'data_stamp', 'inventory_refs', 'modified'):
                        assert saved.get(key) == before_record.get(key), key
                    assert view(page)['character_id'] is None
                    assert (
                        'gespeichert als'
                        in page.locator('#storage-status').inner_text()
                    )
                    assert page.evaluate('window.scrollY') == 0
                elif case in (2, 3, 4):
                    result_before = None
                    if case == 3:
                        for _ in range(3 - view(page)['step']):
                            page.locator('#next').click()
                            settle(page)
                        result_before = page.evaluate('window.__nte_state().result')
                        assert result_before is not None
                        before_state, before_db = view(page), database(page)
                    if case == 2:
                        other = context.new_page()
                        other.goto(origin + '/')
                        ready(other)
                        rpc(other, op='store_named', name='Synthetic other tab')
                        before_db = database(page)
                    else:
                        fault(page, 'quota' if case == 3 else 'abort')
                    named(page)
                    recover_visible(page)
                    unchanged(page, before_state, before_db)
                    if case == 3:
                        assert (
                            page.evaluate('window.__nte_state().result')
                            == result_before
                        )
                        row['visible_result_preserved'] = True
                elif case == 5:
                    fault(page, 'reset')
                    named(page)
                    recover_visible(page)
                    assert view(page) == before_state
                    assert any(
                        r['name'] == 'Synthetic target'
                        for r in doc(database(page))['records']
                    )
                    assert (
                        'Vergleich ist bereits gespeichert'
                        in page.locator('#library-notice').inner_text()
                    )
                elif case == 6:
                    fault(page, 'quota')
                    named(page, new=False)
                    recover_visible(page)
                    page.get_by_role('button', name='Abbrechen', exact=True).click()
                    page.get_by_role(
                        'button', name='Neuer Vergleich', exact=True
                    ).click()
                    page.get_by_role(
                        'button', name='Speichern und neu beginnen', exact=True
                    ).wait_for(state='visible')
                    unchanged(page, before_state, before_db)
                elif case == 7:
                    named(page, new=False)
                    before_db = database(page)
                    before_state = view(page)
                    fault(page, 'reset')
                    choose_new(page)
                    settle(page)
                    recover_visible(page)
                    unchanged(page, before_state, before_db)
                elif case == 8:
                    fault(page, 'reset')
                    choose_new(page)
                    page.get_by_role(
                        'button', name='Ohne Speichern neu beginnen', exact=True
                    ).click()
                    settle(page)
                    recover_visible(page)
                    unchanged(page, before_state, before_db)
                    page.get_by_role('button', name='Abbrechen', exact=True).click()
                    unchanged(page, before_state, before_db)
                elif case == 9:
                    # Preserve a control connection: only the new page lacks IDB.
                    page.close()
                    page = context.new_page()
                    page.set_default_timeout(12000)
                    page.add_init_script(
                        "indexedDB.open=()=>{throw new DOMException('Synthetic unavailable IDB','SecurityError');};"
                    )
                    page.goto(origin + '/')
                    ready(page)
                    rpc(page, op='choose', field='character', value='AKANE')
                    page.locator('#next').click()
                    settle(page)
                    named(page)
                    recover_visible(page)
                    page.get_by_role(
                        'button', name='Trotzdem neu beginnen', exact=True
                    ).click()
                    settle(page)
                    assert view(page)['character_id'] is None
                    assert (
                        'Nicht gespeichert'
                        in page.locator('#storage-status').inner_text()
                    )
                    control = context.new_page()
                    control.goto(origin + '/')
                    ready(control)
                    assert database(control) == before_db
                elif case == 10:
                    fault(page, 'quota')
                    named(page)
                    recover_visible(page)
                    with page.expect_download() as downloaded:
                        page.get_by_role(
                            'button', name='Als JSON sichern', exact=True
                        ).click()
                    raw = Path(downloaded.value.path()).read_bytes()
                    exported = json.loads(raw)
                    rec = exported['records'][0]
                    assert rec['name'] == 'Synthetic target'
                    for key in ('state', 'data_stamp', 'inventory_refs', 'modified'):
                        assert rec.get(key) == before_record.get(key), key
                    target = out / f'{engine}_recovery.json'
                    target.write_bytes(raw)
                    with tempfile.TemporaryDirectory() as td:
                        native = S.ComparisonStore(
                            td,
                            load_extended_catalog(),
                            ns['ns']['metadata']['app_version'],
                        )
                        result = native.import_file(raw)
                        assert (
                            not result['rejected']
                            and native.records[0]['state'] == rec['state']
                        )
                    fault(page, False)
                    page.get_by_role('button', name='Abbrechen', exact=True).click()
                    page.get_by_role(
                        'button', name='Vergleiche importieren', exact=True
                    ).click()
                    page.locator('#library-body input[type=file]').set_input_files(
                        str(target)
                    )
                    page.locator('.import-summary').wait_for(timeout=90000)
                    imported = next(
                        r
                        for r in doc(database(page))['records']
                        if r['name'] == 'Synthetic target'
                    )
                    for key in ('state', 'data_stamp', 'inventory_refs', 'modified'):
                        assert imported.get(key) == rec.get(key), key
                elif case == 11:
                    fault(page, 'quota')
                    named(page)
                    recover_visible(page)
                    page.get_by_role('button', name='Abbrechen', exact=True).click()
                    fault(page, False)
                    dialogs = named(page)
                    assert dialogs == ['prompt'], dialogs
                    assert (
                        sum(
                            r['name'] == 'Synthetic target'
                            for r in doc(database(page))['records']
                        )
                        == 1
                    )
                elif case in (12, 13, 14):
                    named(page, new=False)
                    rpc(page, op='store_named', name='Synthetic untouched')
                    page.reload()
                    ready(page)
                    rpc(
                        page,
                        op='value',
                        group='current',
                        field='ScaleDirect',
                        value='3000',
                    )
                    page.reload()
                    ready(page)
                    before_db = database(page)
                    before_state = view(page)
                    prior = doc(before_db)['records']
                    if case == 14:
                        fault(page, 'quota')
                    dialogs = named(page, new=False, accept=case != 13)
                    assert dialogs == ['prompt', 'confirm'], dialogs
                    if case in (13, 14):
                        unchanged(page, before_state, before_db)
                        if case == 14:
                            recover_visible(page)
                    else:
                        after = doc(database(page))['records']
                        old = next(r for r in prior if r['name'] == 'Synthetic target')
                        changed = next(
                            r for r in after if r['name'] == 'Synthetic target'
                        )
                        assert old['id'] == changed['id']
                        assert changed['state']['current']['ScaleDirect'] == '3000'
                        assert S.canonical(
                            next(r for r in prior if r['name'] == 'Synthetic untouched')
                        ) == S.canonical(
                            next(r for r in after if r['name'] == 'Synthetic untouched')
                        )
                elif case == 15:
                    fault(page, 'reset')
                    named(page)
                    assert page.evaluate('window.__e02_intercepted.reset')
                    page.close()
                    page = context.new_page()
                    page.goto(origin + '/')
                    ready(page)
                    assert any(
                        r['name'] == 'Synthetic target'
                        for r in doc(database(page))['records']
                    )
                    row['boundary'] = (
                        'Named transaction completed; reset intercepted and aborted before commit; original tab closed'
                    )
                elif case == 16:
                    choose_new(page)
                    page.get_by_role('button', name='Abbrechen', exact=True).click()
                    unchanged(page, before_state, before_db)
                    for value in (None, '', 'x' * 41):
                        choose_new(page)

                        def answer(d, value=value):
                            d.dismiss() if value is None else d.accept(value)

                        page.once('dialog', answer)
                        page.get_by_role(
                            'button', name='Speichern und neu beginnen', exact=True
                        ).click()
                        settle(page)
                        unchanged(page, before_state, before_db)
                        page.locator('#close-library').click()
                    # Empty reset is a separate fresh browser storage context.
                    empty_context = browser.new_context(
                        viewport={'width': 390, 'height': 844}, has_touch=True
                    )
                    empty = empty_context.new_page()
                    empty.goto(origin + '/')
                    ready(empty)
                    choose_new(empty)
                    settle(empty)
                    assert not empty.locator('#library-dialog').is_visible()
                    assert view(empty)['character_id'] is None
                    assert (
                        'gespeichert als'
                        not in empty.locator('#storage-status').inner_text()
                    )
                    empty_context.close()
                    row['empty_reset'] = (
                        'PASS: independent empty context, no question or prior-name notice'
                    )
                final_db = database(page) if case != 9 else database(control)
                reopened = context.new_page()
                reopened.goto(origin + '/')
                ready(reopened)
                assert database(reopened) == final_db
                page.screenshot(
                    path=str(out / f'{engine}_E02_{case:02}.png'), full_page=True
                )
                row.update(
                    status='PASS',
                    database_before=before_db,
                    database_after=final_db,
                    state_before=before_state,
                    state_after=view(page),
                )
            except Exception as error:
                row.update(
                    status='FAIL', error=str(error), stack=traceback.format_exc()
                )
                try:
                    page.screenshot(
                        path=str(out / f'{engine}_E02_{case:02}_failure.png'),
                        full_page=True,
                    )
                except Exception:
                    pass
            results.append(row)
            (out / 'RESULT.json').write_text(
                json.dumps(
                    {
                        'test_sha256': hashlib.sha256(Path(__file__).read_bytes())
                        .hexdigest()
                        .upper(),
                        'requested_cases': selected_cases,
                        'cases': results,
                        'failed': sum(x['status'] != 'PASS' for x in results),
                    },
                    ensure_ascii=False,
                    indent=2,
                )
                + '\n',
                encoding='utf-8',
                newline='\n',
            )
            print(engine, case, row['status'], row.get('error', ''), flush=True)
            context.close()
        browser.close()
ns['ns']['server'].shutdown()
sys.exit(any(x['status'] != 'PASS' for x in results))
