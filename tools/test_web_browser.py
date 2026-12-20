"""CI-only real Chromium/WebKit Worker, UI, offline and network evidence."""

import os

assert os.environ.get('GITHUB_ACTIONS') == 'true', 'Browser execution is CI-only'
import functools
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
from playwright.sync_api import sync_playwright
from build_web import CSP

site = Path(sys.argv[1]).resolve()
out = Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=False)
native = json.loads(Path(sys.argv[3]).read_text(encoding='utf-8'))
expected = json.dumps(native, ensure_ascii=False, sort_keys=True)
failure = None
network = []
results = []
measurements = []


class Handler(http.server.SimpleHTTPRequestHandler):
    bandwidth_lock = threading.Lock()
    next_byte_time = 0.0
    served_bytes = 0
    retry_failures = 1
    update_generation = 'A'

    def do_GET(self):
        if self.path == '/retry/python.zip' and type(self).retry_failures:
            type(self).retry_failures -= 1
            self.send_error(503, 'CI intentional one-shot load failure')
            return
        if self.path in ('/update/build.json', '/update/sw.js'):
            raw = (site / self.path.rsplit('/', 1)[1]).read_bytes()
            if self.path.endswith('build.json'):
                obj = json.loads(raw)
                obj['ci_update_marker'] = type(self).update_generation
                raw = json.dumps(obj).encode('utf-8')
                content_type = 'application/json'
            else:
                raw = raw.replace(
                    b"'; const FILES=",
                    (
                        '-CI_' + type(self).update_generation + "'; const FILES="
                    ).encode(),
                )
                content_type = 'text/javascript'
            self.send_response(200)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(raw)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(raw)
            return
        super().do_GET()

    def end_headers(self):
        self.send_header('Content-Security-Policy', CSP)
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        super().end_headers()

    def log_message(self, *args):
        pass

    def translate_path(self, path):
        for prefix in ('/product-slow', '/product'):
            if path.startswith(prefix + '/'):
                original = Path(super().translate_path(path[len(prefix) :]))
                return str(site.with_name('web') / original.relative_to(site))
        for prefix in ('/slow', '/retry', '/update'):
            if path.startswith(prefix + '/'):
                path = path[len(prefix) :]
                break
        return super().translate_path(path)

    def copyfile(self, source, output):
        slow = self.path.startswith(('/slow/', '/product-slow/'))
        if slow:
            time.sleep(0.15)
        while chunk := source.read(32768):
            if slow:
                with self.bandwidth_lock:
                    now = time.perf_counter()
                    reserved = max(type(self).next_byte_time, now)
                    type(self).next_byte_time = reserved + len(chunk) / 200000
                time.sleep(max(0, reserved - time.perf_counter()))
            output.write(chunk)
            with self.bandwidth_lock:
                type(self).served_bytes += len(chunk)


server = http.server.ThreadingHTTPServer(
    ('127.0.0.1', 0), functools.partial(Handler, directory=str(site))
)
threading.Thread(target=server.serve_forever, daemon=True).start()
origin = f'http://127.0.0.1:{server.server_port}'


def until(page, expression, timeout=300000):
    deadline = time.perf_counter() + timeout / 1000
    while time.perf_counter() < deadline:
        if page.evaluate('() => (' + expression + ')'):
            return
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


def retry_and_update(browser, browser_name):
    errors = []
    context = browser.new_context(has_touch=True)
    listen(context, browser_name + '_retry', errors)
    page = context.new_page()
    Handler.retry_failures = 1
    page.goto(origin + '/retry/')
    page.locator('#retry').wait_for(state='visible', timeout=120000)
    assert 'Rechenkern' in page.locator('#status').inner_text()
    assert page.locator('#next').is_disabled()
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
    page.evaluate('navigator.serviceWorker.ready')
    page.reload()
    ready(page)
    until(page, 'navigator.serviceWorker.controller !== null')
    marker = "async()=> (await (await fetch('./build.json')).json()).ci_update_marker"
    assert page.evaluate(marker) == 'A'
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
    assert len(matches) == 1, (
        'Pinned test-driver structure changed; do not broaden patch'
    )
    path, original, content = matches[0]
    fixed, count = pattern.subn('const syncAnimations = false;', content)
    assert count == 1
    backup = out / 'PLAYWRIGHT_DRIVER_ORIGINAL.js'
    backup.write_bytes(original)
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
    with sync_playwright() as pw:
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
                    field = page.locator(
                        'input[data-group="y"][data-field="ScaleDirect"]'
                    )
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
                    assert page.evaluate('window.__nte_state().result') is None
                    for _ in range(3):
                        page.locator('#next').tap()
                        page.wait_for_timeout(100)
                    assert (
                        page.evaluate('window.__nte_state().result.engine.Verdict')
                        is None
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
                    context.close()
            retry_and_update(browser, browser_name)
            # Measure the exact production package, not the larger CI fixture package.
            for prefix, throttle in (
                ('/product/', 'unthrottled'),
                ('/product-slow/', 'shared_1_6Mbps_150ms'),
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
                        'scope': 'Exact production directory web/, no qa.zip or CI probes; shared server bandwidth budget for slow route, not native radio.',
                    }
                )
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
            browser.close()
except BaseException:
    failure = traceback.format_exc()
    raise
finally:
    server.shutdown()
    (out / 'results.json').write_text(
        json.dumps(
            {
                'tests': results,
                'measurements': measurements,
                'network': network,
                'server_bytes_served': Handler.served_bytes,
                'production_package_bytes': sum(
                    p.stat().st_size
                    for p in site.with_name('web').rglob('*')
                    if p.is_file()
                ),
                'ci_package_bytes': sum(
                    p.stat().st_size for p in site.rglob('*') if p.is_file()
                ),
                'status': 'PASS' if len(results) == 18 and failure is None else 'FAIL',
                'failure': failure,
            },
            ensure_ascii=False,
            indent=2,
        )
        + '\n',
        encoding='utf-8',
        newline='\n',
    )
