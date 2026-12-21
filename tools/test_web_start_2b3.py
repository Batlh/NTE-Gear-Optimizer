import os

assert os.environ.get('GITHUB_ACTIONS') == 'true', 'CI only'
from pathlib import Path
import functools, hashlib, http.server, json, threading, time, ast, re, playwright
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright
from build_web import CSP

baseline = Path('build/baseline/web').resolve()
candidate = Path('build/web').resolve()
out = Path('build/start-cases')
out.mkdir(parents=True, exist_ok=False)
provenance = {
    'order_sha256': '1F6E2BDA4BB98D6F63641C279376B3956DDB34FD85F7645FA41E75813775B986'
}
for label, directory in [('before', baseline), ('after', candidate)]:
    raw_manifest = (directory / 'FILE_HASHES.json').read_bytes()
    manifest = json.loads(raw_manifest)
    for filename, expected in manifest.items():
        assert (
            hashlib.sha256((directory / filename).read_bytes()).hexdigest() == expected
        ), (label, filename)
    metadata = json.loads((directory / 'build.json').read_bytes())
    provenance[label] = {
        'commit': metadata['commit'],
        'manifest_sha256': hashlib.sha256(raw_manifest).hexdigest(),
        'files': len(manifest) + 1,
    }
assert provenance['before']['commit'] == '274ba1fc712a1e0d5c26c208bc9bc6794342224d'


class Handler(http.server.BaseHTTPRequestHandler):
    roots = {}
    transfers = []

    def log_message(self, *args):
        pass

    def send_error(self, code, message=None, explain=None):
        raw = (str(code) + ' ' + (message or 'Not available')).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'text/plain; charset=utf-8')
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Content-Security-Policy', CSP)
        self.end_headers()
        sent = 0
        try:
            self.wfile.write(raw)
            sent = len(raw)
        except BrokenPipeError, ConnectionResetError:
            pass
        prefix = next((key for key in self.roots if self.path.startswith(key)), '')
        self.transfers.append(
            {
                'prefix': prefix,
                'file': self.path[len(prefix) :],
                'body_bytes': sent,
                'status': code,
            }
        )

    def do_GET(self):
        path = self.path.split('?', 1)[0]
        prefix = next((key for key in self.roots if path.startswith(key)), None)
        if prefix is None:
            self.send_error(404)
            return
        config = self.roots[prefix]
        mode = config['mode']
        root = config['root']
        name = path[len(prefix) :] or 'index.html'
        if name == '__poison':
            self.send_response(307)
            self.send_header('Location', prefix)
            self.end_headers()
            return
        if (
            name == 'index.html'
            and path.endswith('index.html')
            and mode in ('redirect', 'migration')
        ):
            self.send_response(307)
            self.send_header('Location', prefix)
            self.end_headers()
            return
        if (
            (mode == 'sw404' and name == 'sw.js')
            or (mode == 'license404' and name == 'licenses/MIT.txt')
            or (mode == 'core404' and name == 'python.zip')
        ):
            self.send_error(404)
            return
        if mode == 'sw_foreign' and name == 'sw.js':
            self.send_response(307)
            self.send_header('Location', 'https://nte-invalid.invalid/sw.js')
            self.end_headers()
            return
        target = (root / name).resolve()
        if not target.is_relative_to(root) or not target.is_file():
            self.send_error(404)
            return
        raw = target.read_bytes()
        if mode == 'license_wrong' and name == 'licenses/MIT.txt':
            raw += b'wrong hash fixture'
        if mode == 'stall' and name == 'licenses/MIT.txt':
            time.sleep(50)
        kind = (
            'text/javascript'
            if name.endswith(('.js', '.mjs'))
            else 'application/wasm'
            if name.endswith('.wasm')
            else 'application/json'
            if name.endswith('.json')
            else 'text/html'
            if name.endswith('.html')
            else 'text/css'
            if name.endswith('.css')
            else 'image/svg+xml'
            if name.endswith('.svg')
            else 'application/octet-stream'
        )
        self.send_response(200)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Content-Security-Policy', CSP)
        self.send_header(
            'Cache-Control',
            'no-cache'
            if name in ('index.html', 'sw.js', 'build.json')
            else 'public,max-age=31536000',
        )
        self.end_headers()
        sent = 0
        try:
            self.wfile.write(raw)
            sent = len(raw)
        except BrokenPipeError, ConnectionResetError:
            pass
        self.transfers.append({'prefix': prefix, 'file': name, 'body_bytes': sent})


server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
origin = f'http://127.0.0.1:{server.server_port}'
cases = [
    'normal',
    'sw404',
    'sw_foreign',
    'blocked',
    'license404',
    'license_wrong',
    'cache_write',
    'stall',
    'no_control',
    'redirect',
    'migration',
    'core404',
]
results = []


def wait_state(page, seconds=65, max_navigations=None):
    deadline = time.perf_counter() + seconds
    while time.perf_counter() < deadline:
        if max_navigations is not None and len(navigation) > max_navigations:
            return False
        try:
            page.locator('#content h2').wait_for(state='visible', timeout=200)
            return True
        except Exception:
            pass
        try:
            page.locator('#retry').wait_for(state='visible', timeout=100)
            return False
        except Exception:
            pass
    return False


def database(page):
    return page.evaluate(
        "async()=>{const io=await import('./database.js');const db=await io.openDatabase();const files=await io.readFiles(db);db.close();return JSON.stringify(Object.fromEntries(Object.entries(files).sort(([a],[b])=>a.localeCompare(b))));}"
    )


observer_source = Path('tools/test_web_browser.py').read_text(encoding='utf-8')
observer_tree = ast.parse(observer_source)
observer = next(
    node
    for node in observer_tree.body
    if isinstance(node, ast.FunctionDef)
    and node.name == 'prevent_test_driver_style_injection'
)
exec(
    compile(
        ast.get_source_segment(observer_source, observer),
        'pinned_observer_helper',
        'exec',
    ),
    globals(),
)
globals()['prevent_test_driver_style_injection']()

try:
    with sync_playwright() as playwright:
        for engine in ['chromium', 'webkit']:
            browser = getattr(playwright, engine).launch()
            for version, root in [('before', baseline), ('after', candidate)]:
                for case in cases:
                    prefix = f'/{version}/{engine}/{case}/'
                    config = {'root': root, 'mode': case}
                    Handler.roots[prefix] = config
                    context = browser.new_context(
                        viewport={'width': 375, 'height': 667},
                        has_touch=True,
                        is_mobile=True,
                        service_workers='block' if case == 'blocked' else 'allow',
                    )
                    requests = []
                    errors = []
                    page_errors = []
                    navigation = []
                    blocked = []
                    unverified = None
                    context.on('request', lambda request: requests.append(request.url))
                    context.route(
                        'https://nte-invalid.invalid/**',
                        lambda route: (
                            blocked.append(route.request.url),
                            route.abort(),
                        ),
                    )
                    if case == 'no_control':
                        context.add_init_script(
                            "Object.defineProperty(window,'sessionStorage',{get(){throw new DOMException('blocked','SecurityError')}});navigator.serviceWorker.register=async()=>({active:{}});Object.defineProperty(navigator.serviceWorker,'controller',{get:()=>null});"
                        )
                    page = context.new_page()
                    page.on('pageerror', lambda error: page_errors.append(str(error)))
                    page.on(
                        'request',
                        lambda request: (
                            navigation.append(request.url)
                            if request.is_navigation_request()
                            and request.redirected_from is None
                            and request.frame == page.main_frame
                            else None
                        ),
                    )
                    fault_hooks = []
                    if case == 'cache_write':
                        context.add_init_script(
                            "window.__nte_cache_faults=0;navigator.serviceWorker.addEventListener('message',event=>{if(event.data?.type==='nte_ci_cache_fault')window.__nte_cache_faults++;});"
                        )

                        def inject_cache_error(worker):
                            try:
                                observed = worker.evaluate(
                                    "()=>{Cache.prototype.put=function(){self.clients.matchAll({type:'window',includeUncontrolled:true}).then(clients=>clients.forEach(client=>client.postMessage({type:'nte_ci_cache_fault'})));throw new DOMException('CI cache write denied','QuotaExceededError');};return 'installed';}"
                                )
                                fault_hooks.append({'installed': observed})
                            except Exception as error:
                                fault_hooks.append({'error': str(error)})

                        context.on('serviceworker', inject_cache_error)
                    scenario_navigation_start = 0
                    initial_generation = False
                    preserved = None
                    if case == 'migration':
                        config['root'] = baseline
                        config['mode'] = 'normal'
                        page.goto(origin + prefix)
                        initial_generation = wait_state(page)
                        if initial_generation:
                            page.evaluate(
                                "async()=>{await window.__nte_rpc({op:'store_named',name:'Migration erhalten'});}"
                            )
                            raw = json.loads(
                                Path(
                                    'tests/fixtures/inventory_2c2/inventory_examples/01_module.json'
                                ).read_bytes()
                            )
                            payload = (
                                __import__('base64')
                                .b64encode(json.dumps(raw).encode())
                                .decode()
                            )
                            page.evaluate(
                                "async raw=>await window.__nte_rpc({op:'store_import',type:'inventory',payload_b64:raw})",
                                payload,
                            )
                            old_database = database(page)
                            config['mode'] = 'migration'
                            poisoned = page.evaluate(
                                "async()=>{const response=await fetch('./__poison');if(!response.redirected)return false;const name=(await caches.keys()).find(n=>n.startsWith('nte-2B-2-'));await(await caches.open(name)).put(new URL('./index.html',location),response);return true;}"
                            )
                            assert poisoned, (
                                'Must seed an actual redirected baseline response'
                            )
                            scenario_navigation_start = len(navigation)
                            config['root'] = root
                            helper = context.new_page()
                            helper.goto(origin + prefix + 'build.json')
                            try:
                                helper.evaluate(
                                    "async()=>await Promise.race([(async()=>await(await navigator.serviceWorker.getRegistration()).update())(),new Promise((_,reject)=>setTimeout(()=>reject(Error('CI update observation timeout')),30000))])"
                                )
                            except Exception as error:
                                errors.append('Update helper context: ' + str(error))
                            time.sleep(3)
                    started = time.perf_counter()
                    try:
                        page.goto(
                            origin
                            + prefix
                            + ('index.html?query=kept' if case == 'redirect' else ''),
                            wait_until='commit',
                            timeout=45000,
                        )
                    except Exception as error:
                        errors.append(str(error))
                    ready = wait_state(
                        page,
                        70 if case == 'stall' else 45,
                        max_navigations=3 if case == 'no_control' else None,
                    )
                    initial_navigation_end = len(navigation)
                    automatic = max(
                        0, initial_navigation_end - scenario_navigation_start - 1
                    )
                    warning = False
                    body = ''
                    extra = {}
                    try:
                        body = page.locator('body').inner_text(timeout=3000)
                        warning = page.locator('#offline-status').is_visible()
                        if case == 'core404':
                            passed = (
                                not ready
                                and page.locator('#retry').is_visible()
                                and 'Rechenkern' in body
                            )
                        else:
                            passed = ready
                        if version == 'after':
                            passed = passed and automatic <= 1
                        if version == 'after' and case not in (
                            'normal',
                            'redirect',
                            'migration',
                            'core404',
                        ):
                            passed = passed and warning and automatic <= 1
                        if ready and case in ('normal', 'redirect'):
                            page.reload()
                            assert wait_state(page)
                            second = context.new_page()
                            second.goto(origin + prefix + 'index.html?second=1')
                            assert wait_state(second)
                            second.close()
                            context.set_offline(True)
                            for suffix in [
                                '',
                                'index.html',
                                '?offline=1',
                                'index.html?offline=1',
                            ]:
                                page.goto(origin + prefix + suffix)
                                assert wait_state(page)
                            context.set_offline(False)
                        if ready and case == 'migration':
                            preserved = database(page) == old_database
                            passed = passed and preserved
                        if ready and case == 'license_wrong':
                            cached = page.evaluate(
                                "async()=>{for(const name of await caches.keys()){const r=await(await caches.open(name)).match(new URL('./licenses/MIT.txt',location));if(r && (await r.text()).includes('wrong hash fixture'))return true;}return false;}"
                            )
                            passed = passed and not cached
                        if version == 'after' and ready:
                            extra['debug'] = json.loads(
                                page.evaluate('window.__nte_debug_report()')
                            )
                            passed = passed and not page_errors
                            if case == 'stall':
                                reasons = [
                                    event.get('message', '')
                                    for event in extra['debug']['events']
                                    if event.get('event') == 'offline_unavailable'
                                ]
                                passed = (
                                    passed
                                    and any(
                                        '30 Sekunden' in reason for reason in reasons
                                    )
                                    and time.perf_counter() - started >= 30
                                )
                    except Exception as error:
                        errors.append(str(error))
                        passed = False
                    try:
                        page.screenshot(
                            path=str(out / f'{version}_{engine}_{case}.png'),
                            caret='initial',
                        )
                    except Exception as error:
                        errors.append('Screenshot: ' + str(error))
                        passed = False
                    if case == 'cache_write':
                        try:
                            fault_calls = page.evaluate(
                                '()=>window.__nte_cache_faults||0'
                            )
                        except Exception:
                            fault_calls = 0
                        extra['cache_fault_hooks'] = fault_hooks
                        extra['cache_fault_calls'] = fault_calls
                        if not fault_calls:
                            unverified = 'No actual Cache.put failure observed through the serviceworker inspection hook in this engine; NOT PASS.'
                    if unverified:
                        status = 'UNVERIFIED'
                    else:
                        status = 'PASS' if passed else 'FAIL'
                    results.append(
                        {
                            'engine': engine,
                            'version': version,
                            'case': case,
                            'status': status,
                            'started': ready,
                            'offline_warning': warning,
                            'automatic_reload_count': automatic,
                            'navigation_requests': list(navigation),
                            'navigation_measurement_start': scenario_navigation_start,
                            'initial_navigation_end': initial_navigation_end,
                            'followup_manual_navigations': len(navigation)
                            - initial_navigation_end,
                            'bytes': sum(
                                r['body_bytes']
                                for r in Handler.transfers
                                if r['prefix'] == prefix
                            ),
                            'elapsed_ms': 1000 * (time.perf_counter() - started),
                            'migration_database_preserved': preserved,
                            'unverified': unverified,
                            'blocked_foreign_attempts': blocked,
                            'requests': requests,
                            'errors': errors,
                            'page_errors': page_errors,
                            'body': body,
                            **extra,
                        }
                    )
                    (out / 'results.json').write_text(
                        json.dumps(
                            {
                                'provenance': provenance,
                                'cases': results,
                                'transfers': Handler.transfers,
                            },
                            indent=2,
                        )
                        + '\n',
                        encoding='utf-8',
                        newline='\n',
                    )
                    context.close()
            browser.close()
finally:
    server.shutdown()
assert len(results) == 48
assert all(
    row['status'] in ('PASS', 'UNVERIFIED')
    for row in results
    if row['version'] == 'after'
), [row for row in results if row['version'] == 'after' and row['status'] == 'FAIL']
