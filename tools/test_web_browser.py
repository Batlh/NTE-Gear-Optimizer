"""CI-only real Chromium/WebKit Worker, UI, offline and network evidence."""

import os

assert os.environ.get('GITHUB_ACTIONS') == 'true', 'Browser execution is CI-only'
import functools
import gzip
import hashlib
import playwright
import http.server
import json
import re
import sys
import threading
import traceback
import time
from pathlib import Path
from playwright.sync_api import sync_playwright, Error as PlaywrightError
from build_web import CSP
from prepare_web_fixtures import prepare
from web_storage_browser_cases import new_views, full_storage

site = Path(sys.argv[1]).resolve()
out = Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=False)
native = json.loads(Path(sys.argv[3]).read_text(encoding='utf-8'))
expected = json.dumps(native, ensure_ascii=False, sort_keys=True)
failure = None
network = []
results = []
measurements = []
metadata = json.loads((site / 'build.json').read_bytes())
fixtures = out / 'fixtures'
prepare(fixtures, metadata)


class Handler(http.server.SimpleHTTPRequestHandler):
    bandwidth_lock = threading.Lock()
    next_times = {}
    served_bytes = 0
    retry_failures = 2
    corrupt_pyzip = False
    update_generation = 'A'
    transfers = []
    compressed = {}

    def end_headers(self):
        self.send_header('Content-Security-Policy', CSP)
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        super().end_headers()

    def log_message(self, *args):
        pass

    def translate_path(self, path):
        for prefix in ('/product-fast', '/product-slow', '/product'):
            if path.startswith(prefix + '/'):
                original = Path(super().translate_path(path[len(prefix) :]))
                return str(site.with_name('web') / original.relative_to(site))
        for prefix in ('/slow', '/retry', '/update', '/cache-loss'):
            if path.startswith(prefix + '/'):
                path = path[len(prefix) :]
                break
        return super().translate_path(path)

    def fixture_body(self, name):
        raw = (site / name).read_bytes()
        if name == 'build.json':
            obj = json.loads(raw)
            obj['ci_update_marker'] = type(self).update_generation
            return json.dumps(obj).encode('utf-8')
        if name == 'worker.js':
            source = raw.decode('utf-8')
            hashes = json.loads(
                re.search(r'const CORE_HASHES=(\{[^\n]*\});', source)[1]
            )
            hashes['build.json'] = hashlib.sha256(
                self.fixture_body('build.json')
            ).hexdigest()
            return re.sub(
                r'const CORE_HASHES=\{[^\n]*\};',
                lambda match: (
                    'const CORE_HASHES=' + json.dumps(hashes, sort_keys=True) + ';'
                ),
                source,
            ).encode('utf-8')
        if name == 'app.js':
            return (
                raw
                + (
                    '\nwindow.__ci_update_marker='
                    + json.dumps(type(self).update_generation)
                    + ';\n'
                ).encode()
            )
        return raw

    def do_GET(self):
        path = self.path.split('?', 1)[0]
        if path == '/retry/python.zip' and type(self).retry_failures:
            type(self).retry_failures -= 1
            self.send_error(503, 'CI intentional load failure')
            return
        if path.startswith('/update/') and path.rsplit('/', 1)[1] in (
            'build.json',
            'app.js',
            'worker.js',
            'sw.js',
        ):
            name = path.rsplit('/', 1)[1]
            if name == 'sw.js':
                raw = (site / name).read_bytes().decode('utf-8')
                raw = re.sub(
                    r"const VERSION='([^']+)';",
                    lambda m: (
                        "const VERSION='"
                        + m[1]
                        + '-CI_'
                        + type(self).update_generation
                        + "';"
                    ),
                    raw,
                )
                manifest = json.loads(re.search(r'const FILES=(\{[^\n]*\});', raw)[1])
                for item in ('build.json', 'app.js', 'worker.js'):
                    manifest[item] = hashlib.sha256(self.fixture_body(item)).hexdigest()
                raw = re.sub(
                    r'const FILES=\{[^\n]*\};',
                    lambda m: (
                        'const FILES=' + json.dumps(manifest, sort_keys=True) + ';'
                    ),
                    raw,
                ).encode()
            else:
                raw = self.fixture_body(name)
            file_type = (
                'application/json' if name.endswith('.json') else 'text/javascript'
            )
        else:
            target = Path(self.translate_path(path))
            if target.is_dir():
                target = target / 'index.html'
            if not target.is_file():
                self.send_error(404)
                return
            raw = target.read_bytes()
            if path == '/cache-loss/python.zip' and type(self).corrupt_pyzip:
                raw += b'CI wrong-version fixture'
            file_type = self.guess_type(str(target))
        etag = '"' + hashlib.sha256(raw).hexdigest() + '"'
        if self.headers.get('If-None-Match') == etag:
            self.send_response(304)
            self.send_header('ETag', etag)
            self.end_headers()
            return
        compress = 'gzip' in self.headers.get('Accept-Encoding', '')
        key = hashlib.sha256(raw).hexdigest()
        if compress:
            if key not in self.compressed:
                self.compressed[key] = gzip.compress(raw, compresslevel=6, mtime=0)
            payload = self.compressed[key]
        else:
            payload = raw
        profile = (
            'fast'
            if path.startswith('/product-fast/')
            else 'slow'
            if path.startswith(('/slow/', '/product-slow/'))
            else None
        )
        rate, latency = (1125000, 0.17) if profile == 'fast' else (200000, 0.15)
        self.send_response(200)
        self.send_header('Content-Type', file_type)
        self.send_header('Content-Length', str(len(payload)))
        self.send_header('ETag', etag)
        self.send_header(
            'Cache-Control',
            'no-store'
            if path == '/cache-loss/python.zip'
            else 'no-cache'
            if path.endswith(('sw.js', 'index.html', 'build.json'))
            or path.endswith('/')
            else 'public,max-age=31536000',
        )
        self.send_header('Vary', 'Accept-Encoding')
        if compress:
            self.send_header('Content-Encoding', 'gzip')
        self.end_headers()
        if profile:
            time.sleep(latency)
        sent = 0
        try:
            for offset in range(0, len(payload), 32768):
                chunk = payload[offset : offset + 32768]
                if profile:
                    with self.bandwidth_lock:
                        now = time.perf_counter()
                        reserved = max(self.next_times.get(profile, 0), now)
                        self.next_times[profile] = reserved + len(chunk) / rate
                    time.sleep(max(0, reserved - time.perf_counter()))
                self.wfile.write(chunk)
                sent += len(chunk)
                with self.bandwidth_lock:
                    type(self).served_bytes += len(chunk)
        except BrokenPipeError, ConnectionResetError:
            pass
        finally:
            with self.bandwidth_lock:
                self.transfers.append(
                    {
                        'path': path,
                        'raw_bytes': len(raw),
                        'transferred_bytes': sent,
                        'gzip': compress,
                        'profile': profile,
                        'status': 200,
                    }
                )


server = http.server.ThreadingHTTPServer(
    ('127.0.0.1', 0), functools.partial(Handler, directory=str(site))
)
threading.Thread(target=server.serve_forever, daemon=True).start()
origin = f'http://127.0.0.1:{server.server_port}'


def until(page, expression, timeout=300000):
    deadline = time.perf_counter() + timeout / 1000
    while time.perf_counter() < deadline:
        try:
            if page.evaluate('() => (' + expression + ')'):
                return
        except PlaywrightError as error:
            if not any(
                text in str(error)
                for text in (
                    'Execution context was destroyed',
                    'Cannot find context',
                    'navigation',
                )
            ):
                raise
        if page.locator('#retry').is_visible():
            raise RuntimeError(page.locator('#status').inner_text())
        page.wait_for_timeout(100)
    raise AssertionError('Timed out waiting for actual app state: ' + expression)


def ready(page):
    until(page, 'window.__nte_state && window.__nte_state() !== undefined')
    page.locator('#content h2').wait_for(state='visible')
    page.evaluate(
        '() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))'
    )


def select(page, prefix, label):
    page.get_by_role('button', name=re.compile('^' + re.escape(prefix) + ':')).tap()
    page.locator('#options').get_by_role('button', name=label, exact=True).tap()
    page.wait_for_timeout(100)


def audit(page):
    issues = page.evaluate(
        """()=>({overflow:document.documentElement.scrollWidth>innerWidth+1,buttons:[...document.querySelectorAll('button')].filter(e=>e.getClientRects().length&&!e.closest('dialog:not([open])')).filter(e=>{const r=e.getBoundingClientRect();return r.width<44||r.height<44||e.scrollWidth>e.clientWidth+1}).map(e=>e.textContent)})"""
    )
    assert not issues['overflow'] and not issues['buttons'], issues


def listen(context, label, errors):
    def request(req):
        url = req.url
        network.append({'case': label, 'url': url, 'method': req.method})
        if not url.startswith((origin + '/', 'blob:' + origin + '/')):
            errors.append('Foreign request: ' + url)

    context.on('request', request)
    context.on(
        'page',
        lambda p: (
            p.on('pageerror', lambda error: errors.append(str(error))),
            p.on(
                'console',
                lambda msg: (
                    errors.append(msg.text)
                    if re.search(
                        'Content.Security.Policy|violates.*directive|EvalError',
                        msg.text,
                        re.I,
                    )
                    else None
                ),
            ),
        ),
    )


def screenshot_csp_probe(browser):
    # Separate fixture verifies the precise driver fix eliminates the injection.
    # Unpatched 1.66.0 reproduction retained in WEB_FAILURE_07: both modes 1 CSP event.
    fixture = site / '__ci_screenshot_probe.html'
    fixture.write_text(
        '<!doctype html><html><body><label>CI only<input autofocus></label></body></html>',
        encoding='utf-8',
        newline='\n',
    )
    context = browser.new_context()
    page = context.new_page()
    messages = []
    page.on(
        'console',
        lambda msg: (
            messages.append({'text': msg.text, 'location': msg.location})
            if re.search('Content.Security.Policy|style-src', msg.text, re.I)
            else None
        ),
    )
    page.goto(origin + '/__ci_screenshot_probe.html')
    page.locator('input').focus()
    before = len(messages)
    page.screenshot(path=str(out / 'CSP_SCREENSHOT_DEFAULT_DIAGNOSTIC.png'))
    page.wait_for_timeout(100)
    default_count = len(messages) - before
    before = len(messages)
    page.screenshot(
        path=str(out / 'CSP_SCREENSHOT_CARET_INITIAL_DIAGNOSTIC.png'), caret='initial'
    )
    page.wait_for_timeout(100)
    initial_count = len(messages) - before
    (out / 'CSP_SCREENSHOT_OBSERVER_PROBE.json').write_text(
        json.dumps(
            {
                'scope': 'Separate CI diagnostic HTML, not product page. Deliberately test default screenshot against strict header CSP. Main app console assertions remain unchanged.',
                'default_screenshot_blocked_style_events': default_count,
                'caret_initial_blocked_style_events': initial_count,
                'messages': messages,
            },
            indent=2,
        )
        + '\n',
        encoding='utf-8',
        newline='\n',
    )
    assert default_count == 0 and initial_count == 0, (
        'Test driver still injects styles; inspect diagnostic evidence'
    )
    context.close()


def cache_loss(browser, browser_name):
    errors = []
    context = browser.new_context(has_touch=True)
    listen(context, browser_name + '_cache_loss', errors)
    page = context.new_page()
    page.goto(origin + '/cache-loss/')
    ready(page)
    erase = "async()=>{const name=(await caches.keys()).find(n=>n.startsWith('nte-2B-3-'));const cache=await caches.open(name);await cache.delete(new URL('./python.zip',location));}"
    exists = "async()=>{const name=(await caches.keys()).find(n=>n.startsWith('nte-2B-3-'));return !!(await(await caches.open(name)).match(new URL('./python.zip',location)));}"
    page.evaluate(erase)
    page.reload()
    ready(page)
    assert page.evaluate(exists)
    context.set_offline(True)
    page.evaluate(erase)
    page.reload()
    page.locator('#retry').wait_for(state='visible', timeout=120000)
    assert (
        'erneut versuchen' in page.locator('#status').inner_text().lower()
        or 'rechenkern' in page.locator('#status').inner_text().lower()
    )
    context.set_offline(False)
    Handler.corrupt_pyzip = True
    page.locator('#retry').tap()
    page.wait_for_timeout(1000)
    page.locator('#retry').wait_for(state='visible', timeout=120000)
    assert not page.evaluate(exists), 'Wrong-version response was cached'
    Handler.corrupt_pyzip = False
    page.locator('#retry').tap()
    ready(page)
    assert page.evaluate(exists)
    context.set_offline(True)
    page.reload()
    ready(page)
    assert not errors, errors
    context.close()
    results.append(
        {
            'case': browser_name,
            'kind': 'CACHE_REPAIR_ONLINE_OFFLINE_EXACT_VERSION',
            'status': 'PASS',
            'fixture': 'python.zip no-store HTTP cache; missing SW entry, deliberately wrong network bytes rejected',
        }
    )


def retry_and_update(browser, browser_name):
    errors = []
    context = browser.new_context(has_touch=True)
    listen(context, browser_name + '_retry', errors)
    page = context.new_page()
    Handler.retry_failures = 1000000
    page.goto(origin + '/retry/')
    page.locator('#retry').wait_for(state='visible', timeout=120000)
    assert 'Rechenkern' in page.locator('#status').inner_text()
    assert page.locator('#next').is_disabled()
    Handler.retry_failures = 0
    page.locator('#retry').tap()
    ready(page)
    assert Handler.retry_failures == 0
    assert not errors, errors
    results.append(
        {'case': browser_name, 'kind': 'LOAD_FAILURE_RETRY', 'status': 'PASS'}
    )
    context.close()

    errors = []
    context = browser.new_context(has_touch=True)
    listen(context, browser_name + '_update', errors)
    page = context.new_page()
    Handler.update_generation = 'A'
    page.goto(origin + '/update/')
    ready(page)
    until(page, 'navigator.serviceWorker.controller !== null', timeout=30000)
    page.evaluate('navigator.serviceWorker.ready')
    page.reload()
    ready(page)
    until(page, 'navigator.serviceWorker.controller !== null')
    marker = "async()=> (await (await fetch('./build.json')).json()).ci_update_marker"
    assert page.evaluate(marker) == 'A'
    assert page.evaluate('window.__ci_update_marker') == 'A'
    entry = page.locator('#content input').first
    entry.fill('17,5')
    frames_before_update = page.evaluate('performance.timeOrigin')
    value_before_update = entry.input_value()
    Handler.update_generation = 'B'
    page.evaluate(
        'async()=>await (await navigator.serviceWorker.getRegistration()).update()'
    )
    deadline = time.perf_counter() + 120
    while not page.evaluate(
        'async()=>!!(await navigator.serviceWorker.getRegistration()).waiting'
    ):
        assert time.perf_counter() < deadline, 'Updated worker did not wait'
        page.wait_for_timeout(200)
    assert (
        page.locator('#update-status').inner_text()
        == 'Neue Version bereit. Zum Aktualisieren alle NTE-Tabs schließen und neu öffnen.'
    )
    assert entry.input_value() == value_before_update
    assert page.evaluate('performance.timeOrigin') == frames_before_update
    assert page.evaluate(marker) == 'A', 'Old client mixed the new build metadata'
    page.reload()
    ready(page)
    assert page.evaluate(marker) == 'A', (
        'Reload while old client exists must stay consistent'
    )
    page.close()
    time.sleep(0.5)  # No old controlled client remains; allow activation task.
    page = context.new_page()
    page.goto(origin + '/update/')
    ready(page)
    # The waiting worker is allowed to activate only after all old clients close.
    until(page, 'navigator.serviceWorker.controller !== null')
    assert page.evaluate('window.__ci_update_marker') == 'B'
    assert page.evaluate(marker) == 'B', (
        'New client did not receive complete new generation'
    )
    context.set_offline(True)
    page.reload()
    ready(page)
    assert page.evaluate(marker) == 'B'
    assert not errors, errors
    results.append(
        {
            'case': browser_name,
            'kind': 'SW_UPDATE_NO_MIXED_GENERATION_OFFLINE',
            'status': 'PASS',
            'fixture': 'CI-only build.json marker and SW version overlays; production files unchanged',
        }
    )
    context.close()


def prevent_test_driver_style_injection():
    # Playwright 1.66.0 WebKit screenshot preparation appends an inline body{}
    # stylesheet even for caret='initial'. Disable only this observer mutation;
    # no product code, browser CSP, console assertion, or animation is changed.
    # Source: microsoft/playwright v1.66.0 screenshotter.ts lines45-53,
    # webkit/wkPage.ts shouldToggleStyleSheetToSyncAnimations().
    driver = Path(playwright.__file__).parent / 'driver/package'
    pattern = re.compile(
        re.escape(
            'const syncAnimations = this._page.delegate.shouldToggleStyleSheetToSyncAnimations();'
        )
    )
    matches = []
    for path in driver.rglob('*.js'):
        raw = path.read_bytes()
        if (
            b'const syncAnimations = this._page.delegate.shouldToggleStyleSheetToSyncAnimations();'
            not in raw
        ):
            continue
        content = raw.decode('utf-8')
        if pattern.search(content):
            matches.append((path, raw, content))
    binding_path = driver / '.nte_csp_driver_binding.json'
    original_path = driver / '.nte_csp_driver_original.bin'
    if not matches and binding_path.is_file():
        # A previous browser suite in this SAME disposable CI job already
        # applied this exact observer-only patch. Accept only the bound bytes,
        # not any other occurrence of a permissive replacement string.
        binding = json.loads(binding_path.read_bytes())
        path = (driver / binding['relative_path']).resolve()
        assert driver.resolve() in path.parents
        original = original_path.read_bytes()
        fixed, count = pattern.subn(
            'const syncAnimations = false;', original.decode('utf-8')
        )
        current = path.read_bytes()
        assert count == 1
        assert hashlib.sha256(original).hexdigest() == binding['original_sha256']
        assert hashlib.sha256(current).hexdigest() == binding['patched_sha256']
        assert current == fixed.encode('utf-8')
        (out / 'PLAYWRIGHT_DRIVER_ORIGINAL.js').write_bytes(original)
        return
    assert len(matches) == 1, (
        'Pinned test-driver structure changed; do not broaden patch'
    )
    assert not binding_path.exists() and not original_path.exists()
    path, original, content = matches[0]
    fixed, count = pattern.subn('const syncAnimations = false;', content)
    assert count == 1
    backup = out / 'PLAYWRIGHT_DRIVER_ORIGINAL.js'
    backup.write_bytes(original)
    original_path.write_bytes(original)
    binding_path.write_text(
        json.dumps(
            {
                'relative_path': path.relative_to(driver).as_posix(),
                'original_sha256': hashlib.sha256(original).hexdigest(),
                'patched_sha256': hashlib.sha256(fixed.encode('utf-8')).hexdigest(),
            },
            sort_keys=True,
        )
        + '\n',
        encoding='utf-8',
        newline='\n',
    )
    path.write_text(fixed, encoding='utf-8', newline='\n')
    (out / 'PLAYWRIGHT_OBSERVER_FIX.json').write_text(
        json.dumps(
            {
                'version': '1.66.0',
                'file': path.relative_to(driver).as_posix(),
                'sha256_before': hashlib.sha256(original).hexdigest(),
                'sha256_after': hashlib.sha256(path.read_bytes()).hexdigest(),
                'exact_change': 'Screenshot preparation: const syncAnimations = false; (omit test-only inline animation-flush stylesheet)',
                'reason': 'Avoid test-only inline body{} stylesheet insertion under strict CSP. No product-policy exception.',
                'source': 'https://github.com/microsoft/playwright/blob/v1.66.0/packages/playwright-core/src/server/screenshotter.ts#L45-L53',
            },
            indent=2,
        )
        + '\n',
        encoding='utf-8',
        newline='\n',
    )


try:
    prevent_test_driver_style_injection()
    pw = sync_playwright().start()
    for browser_name in ('chromium', 'webkit'):
        browser = getattr(pw, browser_name).launch()
        if browser_name == 'webkit':
            screenshot_csp_probe(browser)
        for width, height in ((375, 667), (390, 844), (430, 932)):
            for scale in (1, 1.3):
                label = f'{browser_name}_{width}_{height}_{scale}'
                errors = []
                context = browser.new_context(
                    viewport={'width': width, 'height': height},
                    has_touch=True,
                    is_mobile=True,
                    accept_downloads=True,
                )
                if scale == 1.3:
                    context.add_init_script(
                        "document.addEventListener('DOMContentLoaded',()=>document.documentElement.classList.add('font-large'),{once:true})"
                    )
                listen(context, label, errors)
                page = context.new_page()
                transferred_before = Handler.served_bytes
                started = time.perf_counter()
                page.goto(origin + '/')
                ready(page)
                measurements.append(
                    {
                        'case': label,
                        'kind': 'cold_unthrottled',
                        'server_bytes_until_first_UI': Handler.served_bytes
                        - transferred_before,
                        'ms': 1000 * (time.perf_counter() - started),
                    }
                )
                if scale == 1.3:
                    page.evaluate(
                        "document.documentElement.classList.add('font-large')"
                    )
                page.screenshot(
                    path=str(out / (label + '_step1.png')),
                    full_page=True,
                    caret='initial',
                )
                audit(page)
                if (width, height, scale) == (375, 667, 1):
                    actual = page.evaluate(
                        "async()=>await window.__nte_rpc({op:'parity'})"
                    )
                    assert actual == expected, 'Worker/CPython byte mismatch'
                    results.append(
                        {
                            'case': label,
                            'kind': 'PARITY',
                            'core_cases': 67,
                            'opb10_vectors': 22,
                            'mutations': native['mutations'],
                            'status': 'PASS',
                        }
                    )
                character = page.evaluate(
                    'window.__nte_state().characters[0].CharacterName'
                )
                select(page, 'Charakter', character)
                ark_label = page.evaluate(
                    'window.__nte_state().ark_labels[window.__nte_state().arks[0].ArkID]'
                )
                select(page, 'Ark', ark_label)
                select(page, 'Leistungstyp', 'Schaden')
                select(page, 'Skalierung', 'ANG')
                select(page, 'Krit möglich?', 'nein')
                select(page, 'Bruch relevant?', 'nein')
                select(page, 'Zyklusreaktion', 'keine')
                page.locator('#next').tap()
                until(page, 'window.__nte_state().step===1')
                for button in page.locator('main .zero').all():
                    button.tap()
                    page.wait_for_timeout(80)
                field = page.locator('input[data-field="ScaleDirect"]')
                field.fill('100')
                field.press('Tab')
                bonus = page.locator('input[data-field="UniversalPP"]')
                bonus.fill('2.560')
                bonus.press('Tab')
                page.wait_for_timeout(100)
                assert '2,56' in page.locator('main').inner_text()
                bonus.fill('1,5')
                bonus.press('Tab')
                page.wait_for_timeout(100)
                page.screenshot(
                    path=str(out / (label + '_step2.png')),
                    full_page=True,
                    caret='initial',
                )
                audit(page)
                page.locator('#next').tap()
                until(page, 'window.__nte_state().step===2')
                for button in page.locator('main .zero').all():
                    button.tap()
                    page.wait_for_timeout(80)
                field = page.locator('input[data-group="y"][data-field="ScaleDirect"]')
                field.fill('10')
                field.press('Tab')
                page.wait_for_timeout(100)
                page.screenshot(
                    path=str(out / (label + '_step3.png')),
                    full_page=True,
                    caret='initial',
                )
                audit(page)
                page.locator('#next').tap()
                until(page, 'window.__nte_state().step===3')
                assert (
                    page.evaluate('window.__nte_state().result.engine.Verdict')
                    == 'BETTER'
                )
                page.screenshot(
                    path=str(out / (label + '_step4.png')),
                    full_page=True,
                    caret='initial',
                )
                audit(page)
                page.locator('#back').tap()
                until(page, 'window.__nte_state().step===2')
                assert (
                    page.locator(
                        'input[data-group="y"][data-field="ScaleDirect"]'
                    ).input_value()
                    == '10'
                )
                page.locator('#next').tap()
                until(page, 'window.__nte_state().step===3')
                page.locator('#debug').tap()
                with page.expect_download() as downloaded:
                    page.locator('#export-debug').tap()
                report = downloaded.value
                report.save_as(str(out / (label + '_debug.json')))
                debug = json.loads((out / (label + '_debug.json')).read_bytes())
                assert debug['app_version'] and debug['commit'] and debug['events']
                page.evaluate(
                    "()=>{navigator.clipboard.writeText=async()=>{throw new DOMException('CI clipboard denied','NotAllowedError')}}"
                )
                page.locator('#copy-debug').tap()
                until(
                    page,
                    "document.getElementById('debug-note').textContent.startsWith('{')",
                )
                assert (
                    json.loads(page.locator('#debug-note').inner_text())['commit']
                    == debug['commit']
                )
                page.locator('#close-debug').tap()
                until(
                    page, 'navigator.serviceWorker.controller !== null', timeout=30000
                )
                page.evaluate('navigator.serviceWorker.ready')
                started = time.perf_counter()
                page.reload()
                ready(page)
                measurements.append(
                    {
                        'case': label,
                        'kind': 'warm',
                        'ms': 1000 * (time.perf_counter() - started),
                    }
                )
                context.set_offline(True)
                page.reload()
                ready(page)
                assert (
                    page.evaluate('window.__nte_state().result.engine.Verdict')
                    == 'BETTER'
                )
                page.locator('#back').tap()
                until(page, 'window.__nte_state().step===2')
                page.locator('#back').tap()
                until(page, 'window.__nte_state().step===1')
                page.locator('input[data-field="ScaleDirect"]').fill('')
                page.locator('input[data-field="ScaleDirect"]').press('Tab')
                page.locator('#next').tap()
                until(page, 'window.__nte_state().step===2')
                page.locator('#next').tap()
                until(page, 'window.__nte_state().step===3')
                assert (
                    page.evaluate('window.__nte_state().result.engine.Verdict') is None
                )
                assert 'Was fehlt' in page.locator('main').inner_text()
                assert not errors, errors
                results.append(
                    {
                        'case': label,
                        'kind': 'UI_OFFLINE_DEBUG_MISSING_INPUT',
                        'status': 'PASS',
                    }
                )
                context.set_offline(False)
                new_views(page, label, out, fixtures, until, audit)
                results.append(
                    {
                        'case': label,
                        'kind': 'LIBRARY_INVENTORY_CONFLICT_ARCHIVE_TAKE',
                        'status': 'PASS',
                    }
                )
                print(label, 'PASS', flush=True)
                context.close()
        full_storage(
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
        )
        cache_loss(browser, browser_name)
        retry_and_update(browser, browser_name)
        # Measure the exact production package, not the larger CI fixture package.
        for prefix, throttle in (
            ('/product/', 'unthrottled'),
            ('/product-fast/', 'gzip_Fast4G_9Mbps_170ms'),
            ('/product-slow/', 'gzip_1_6Mbps_150ms'),
        ):
            context = browser.new_context(
                viewport={'width': 390, 'height': 844},
                has_touch=True,
                is_mobile=True,
            )
            errors = []
            listen(context, browser_name + '_production_' + throttle, errors)
            page = context.new_page()
            transferred_before = Handler.served_bytes
            started = time.perf_counter()
            page.goto(origin + prefix)
            ready(page)
            measurements.append(
                {
                    'case': browser_name,
                    'kind': 'production_cold_' + throttle,
                    'ms': 1000 * (time.perf_counter() - started),
                    'server_bytes_until_first_UI': Handler.served_bytes
                    - transferred_before,
                    'scope': 'Exact production package; gzip; shared aggregate server profiles, not native device radio.',
                }
            )
            until(page, 'navigator.serviceWorker.controller !== null', timeout=30000)
            page.evaluate('navigator.serviceWorker.ready')
            started = time.perf_counter()
            page.reload()
            ready(page)
            measurements.append(
                {
                    'case': browser_name,
                    'kind': 'production_warm_' + throttle,
                    'ms': 1000 * (time.perf_counter() - started),
                }
            )
            context.set_offline(True)
            page.reload()
            ready(page)
            assert not errors, errors
            context.close()
        print(browser_name, 'all browser cases complete', flush=True)
        browser.close()
except BaseException:
    failure = traceback.format_exc()
    try:
        live_pages = [p for c in browser.contexts for p in c.pages if not p.is_closed()]
        if live_pages:
            page = live_pages[-1]
            observed = page.evaluate(
                "()=>({title:document.getElementById('library-title')?.textContent,notice:document.getElementById('library-notice')?.textContent,body:document.body.innerText,storage:window.__nte_state?.()?.storage,debug:window.__nte_debug_report?JSON.parse(window.__nte_debug_report()):null})"
            )
            (out / 'FAILURE_VIEW.json').write_text(
                json.dumps(observed, ensure_ascii=False, indent=2) + '\n',
                encoding='utf-8',
                newline='\n',
            )
            page.screenshot(path=str(out / 'FAILURE_VIEWPORT.png'), caret='initial')
    except Exception as diagnostic_error:
        (out / 'FAILURE_DIAGNOSTIC_ERROR.txt').write_text(
            str(diagnostic_error), encoding='utf-8', newline='\n'
        )
    raise
finally:
    try:
        if 'pw' in globals():
            pw.stop()
    except Exception:
        pass
    server.shutdown()
    (out / 'results.json').write_text(
        json.dumps(
            {
                'tests': results,
                'measurements': measurements,
                'network': network,
                'server_bytes_served': Handler.served_bytes,
                'http_transfers': Handler.transfers,
                'production_package_bytes': sum(
                    p.stat().st_size
                    for p in site.with_name('web').rglob('*')
                    if p.is_file()
                ),
                'ci_package_bytes': sum(
                    p.stat().st_size for p in site.rglob('*') if p.is_file()
                ),
                'status': 'PASS' if len(results) == 36 and failure is None else 'FAIL',
                'failure': failure,
            },
            ensure_ascii=False,
            indent=2,
        )
        + '\n',
        encoding='utf-8',
        newline='\n',
    )
