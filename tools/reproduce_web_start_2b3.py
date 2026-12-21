import os

assert os.environ.get('GITHUB_ACTIONS') == 'true', 'CI only'
from pathlib import Path
import functools, hashlib, http.server, json, threading, time
from playwright.sync_api import sync_playwright
from build_web import CSP

site = Path('build/baseline/web').resolve()
out = Path('build/start-reproduction')
out.mkdir(parents=True, exist_ok=False)
manifest = json.loads((site / 'FILE_HASHES.json').read_bytes())
for name, value in manifest.items():
    assert hashlib.sha256((site / name).read_bytes()).hexdigest() == value
assert (
    json.loads((site / 'build.json').read_bytes())['commit']
    == '274ba1fc712a1e0d5c26c208bc9bc6794342224d'
)


class Handler(http.server.SimpleHTTPRequestHandler):
    mode = 'normal'

    def end_headers(self):
        self.send_header('Content-Security-Policy', CSP)
        super().end_headers()

    def log_message(self, *args):
        pass

    def do_GET(self):
        path = self.path.split('?', 1)[0]
        if self.mode == 'H01' and path == '/sw.js':
            self.send_error(404)
            return
        if self.mode == 'H02' and path == '/index.html':
            self.send_response(307)
            self.send_header('Location', '/')
            self.end_headers()
            return
        return super().do_GET()


server = http.server.ThreadingHTTPServer(
    ('127.0.0.1', 0), functools.partial(Handler, directory=str(site))
)
threading.Thread(target=server.serve_forever, daemon=True).start()
origin = f'http://127.0.0.1:{server.server_port}'
results = []
try:
    with sync_playwright() as playwright:
        for engine in ['chromium', 'webkit']:
            browser = getattr(playwright, engine).launch()
            for mode in ['normal', 'H01', 'H02']:
                Handler.mode = mode
                context = browser.new_context()
                page = context.new_page()
                errors = []
                requests = []
                navigations = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.on('request', lambda request: requests.append(request.url))
                page.on(
                    'framenavigated',
                    lambda frame: (
                        navigations.append(frame.url)
                        if frame == page.main_frame
                        else None
                    ),
                )
                started = time.perf_counter()
                try:
                    page.goto(
                        origin + '/', wait_until='domcontentloaded', timeout=30000
                    )
                except Exception as error:
                    errors.append(str(error))
                ready = False
                deadline = time.perf_counter() + 30
                while time.perf_counter() < deadline:
                    try:
                        if page.evaluate(
                            '() => Boolean(window.__nte_state && window.__nte_state() !== undefined)'
                        ):
                            ready = True
                            break
                    except Exception as error:
                        errors.append(str(error))
                    page.wait_for_timeout(100)
                try:
                    body = page.locator('body').inner_text(timeout=3000)
                except Exception as error:
                    body = str(error)
                results.append(
                    {
                        'engine': engine,
                        'case': mode,
                        'started': ready,
                        'expected_contract': 'START',
                        'contract_result': 'PASS' if ready else 'FAIL',
                        'baseline_reproduction': 'CONTROL_PASS'
                        if mode == 'normal' and ready
                        else 'REPRODUCED'
                        if mode != 'normal' and not ready
                        else 'NOT_REPRODUCED',
                        'elapsed_ms': 1000 * (time.perf_counter() - started),
                        'navigations': navigations,
                        'requests': requests,
                        'errors': errors,
                        'body': body,
                    }
                )
                context.close()
            browser.close()
finally:
    server.shutdown()
    (out / 'results.json').write_text(
        json.dumps(
            {
                'baseline_commit': '274ba1fc712a1e0d5c26c208bc9bc6794342224d',
                'file_hashes': manifest,
                'cases': results,
            },
            indent=2,
        )
        + '\n',
        encoding='utf-8',
        newline='\n',
    )
assert len(results) == 6
assert all(
    row['started'] if row['case'] == 'normal' else not row['started'] for row in results
), results
print(
    'H01/H02 reproduced against unchanged baseline in BOTH engines; normal controls start.'
)
