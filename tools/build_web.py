"""Reproducible, offline web artefact; no hosting or publication."""

from pathlib import Path
import argparse
import hashlib
import json
import shutil
import subprocess
import tarfile
import zipfile

VERSION = '314.0.8'
RUNTIME_SHA = 'ff3e5f9d9bc8e98ff30b99515535fc24d375994f47a978c61975d653e162ca37'
ROOT = Path(__file__).resolve().parents[1]
CSP = "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; connect-src 'self'; img-src 'self' data:; style-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'"


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def write(path, value):
    path.write_text(value, encoding='utf-8', newline='\n')


def build(destination, runtime_archive, *, ci=False):
    assert not destination.exists(), 'Preserve older builds under distinct paths'
    assert sha(runtime_archive) == RUNTIME_SHA, 'Pyodide checksum mismatch'
    destination.mkdir(parents=True)
    unpacked = destination.parent / (destination.name + '_runtime_source')
    assert not unpacked.exists()
    unpacked.mkdir()
    with tarfile.open(runtime_archive) as archive:
        archive.extractall(unpacked, filter='data')
    runtime_root = next(unpacked.rglob('pyodide.mjs')).parent
    runtime = destination / 'runtime'
    runtime.mkdir()
    # Pyodide core only; no scientific wheels or optional packages.
    names = (
        'pyodide.mjs',
        'pyodide.asm.mjs',
        'pyodide.asm.wasm',
        'python_stdlib.zip',
        'pyodide-lock.json',
    )
    for name in names:
        source = runtime_root / name
        assert source.is_file(), name
        shutil.copyfile(source, runtime / name)
    for name in ('index.html', 'app.css', 'app.js', 'worker.js'):
        shutil.copyfile(ROOT / 'web' / name, destination / name)
    commit = subprocess.check_output(
        ['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True
    ).strip()
    metadata = {
        'app_version': '0.29.0 Web 2B-1 (Test)',
        'commit': commit,
        'pyodide': VERSION,
        'runtime_archive_sha256': RUNTIME_SHA,
        'ci_probes': ci,
        'publication': False,
    }
    source_hashes = {}
    with zipfile.ZipFile(
        destination / 'python.zip', 'x', zipfile.ZIP_DEFLATED
    ) as archive:
        paths = list((ROOT / 'src/nte_gear_optimizer').rglob('*'))
        app = ROOT / 'src/nte_gear_optimizer_app'
        paths += [
            app / name
            for name in (
                '__init__.py',
                'viewmodel.py',
                'catalog.py',
                'texts.py',
                'numeric_domains.py',
                'performance.py',
                'legacy_reference.py',
                'ark_types.py',
            )
        ]
        paths += [
            app / 'assets' / name
            for name in (
                'catalog.json',
                'character_ark_types.json',
                'legacy_v028_reference.json',
                'legacy_v028_reference_manifest.json',
            )
        ]
        paths += [ROOT / 'web/adapter.py']
        for path in sorted(set(paths)):
            if (
                not path.is_file()
                or '__pycache__' in path.parts
                or path.suffix == '.pyc'
                or '_REV_' in path.name
            ):
                continue
            name = path.relative_to(ROOT).as_posix()
            raw = path.read_bytes()
            info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, raw)
            source_hashes[name] = hashlib.sha256(raw).hexdigest()
    metadata['python_sources'] = source_hashes
    write(
        destination / 'build.json',
        json.dumps(metadata, ensure_ascii=False, sort_keys=True) + '\n',
    )
    if ci:
        with zipfile.ZipFile(
            destination / 'qa.zip', 'x', zipfile.ZIP_DEFLATED
        ) as archive:
            for path in sorted((ROOT / 'tests').rglob('*')):
                if (
                    path.is_file()
                    and path.suffix in ('.py', '.json', '.tsv')
                    and '__pycache__' not in path.parts
                ):
                    archive.write(path, path.relative_to(ROOT).as_posix())
    shutil.copyfile(
        ROOT / 'design/design_tokens.json', destination / 'design_tokens.json'
    )
    shutil.copyfile(app / 'assets/DejaVuSans.ttf', destination / 'font.ttf')
    shutil.copyfile(app / 'assets/icons/kiwi_icon_512.png', destination / 'kiwi.png')
    licenses = destination / 'licenses'
    licenses.mkdir()
    for path in runtime_root.rglob('*'):
        if path.is_file() and any(
            word in path.name.lower() for word in ('license', 'copyright', 'notice')
        ):
            target = licenses / (
                'pyodide_' + path.relative_to(runtime_root).as_posix().replace('/', '_')
            )
            shutil.copyfile(path, target)
    for name, source in [
        ('MIT.txt', ROOT / 'LICENSE'),
        ('DejaVu.txt', app / 'assets/LICENSE_DEJAVU.txt'),
        ('DATA_SOURCES.md', ROOT / 'data/SOURCES.md'),
        ('THIRD_PARTY_NOTICES.md', ROOT / 'THIRD_PARTY_NOTICES.md'),
    ]:
        shutil.copyfile(source, licenses / name)
    for name in (
        'CPython_PSF.txt',
        'OpenSSL_APACHE2.txt',
        'Pyodide_314_0_8_LICENSE.txt',
        'Pyodide_314_0_8_SOURCE.json',
    ):
        shutil.copyfile(ROOT / 'third_party_licenses' / name, licenses / name)
    write(
        destination / 'headers.txt',
        'Content-Security-Policy: '
        + CSP
        + '\nX-Content-Type-Options: nosniff\nReferrer-Policy: no-referrer\n',
    )
    manifest = {
        p.relative_to(destination).as_posix(): sha(p)
        for p in sorted(destination.rglob('*'))
        if p.is_file()
    }
    version = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
    urls = json.dumps(['./' + name for name in manifest])
    service_worker = (
        f"const VERSION='nte-2B-1-{version}'; const FILES={urls};\n"
        + """
self.addEventListener('install', event=>event.waitUntil((async()=>{
 const cache=await caches.open(VERSION); await cache.addAll(FILES);
})()));
// Waiting worker activates only after old clients close: no mixed-version claim.
self.addEventListener('fetch', event=>{
 if(event.request.method!=='GET'||new URL(event.request.url).origin!==self.location.origin)return;
 const url=new URL(event.request.url); let relative='./'+url.pathname.slice(new URL(self.registration.scope).pathname.length);
 if(relative==='./')relative='./index.html';
 if(!FILES.includes(relative))return;
 event.respondWith((async()=>{const cache=await caches.open(VERSION); const saved=await cache.match(new URL(relative,self.registration.scope)); if(saved)return saved; throw Error('Offline app file unavailable');})());
});
"""
    )
    write(destination / 'sw.js', service_worker)
    manifest['sw.js'] = sha(destination / 'sw.js')
    write(
        destination / 'FILE_HASHES.json',
        json.dumps(manifest, indent=2, sort_keys=True) + '\n',
    )
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('destination', type=Path)
    parser.add_argument('runtime_archive', type=Path)
    parser.add_argument('--ci', action='store_true')
    options = parser.parse_args()
    result = build(options.destination, options.runtime_archive, ci=options.ci)
    print(json.dumps({'files': len(result), 'scope': 'BUILD_ONLY_NO_PUBLICATION'}))
