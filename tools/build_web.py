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
    for name in (
        'index.html',
        'app.css',
        'app.js',
        'worker.js',
        'database.js',
        'library.js',
        'console.js',
        'virtual_keyboard.js',
        'variable_rows.js',
    ):
        shutil.copyfile(ROOT / 'web' / name, destination / name)
    commit = subprocess.check_output(
        ['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True
    ).strip()
    metadata = {
        'app_version': '0.29.0 Web 2D-5c (Test)',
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
                'ark_values_display.py',
                'comparison_actions.py',
                'catalog.py',
                'texts.py',
                'numeric_domains.py',
                'performance.py',
                'legacy_reference.py',
                'ark_types.py',
                'comparison_storage.py',
                'data_stamps.py',
                'game_names.py',
                'inventory_cards.py',
                'import_control.py',
                'inventory_store.py',
                'inventory_codec.py',
                'inventory_schema.py',
                'inventory_canonical.py',
                'inventory_adapter.py',
                'stat_aliases.py',
                'guide_display.py',
                'guide_table_model.py',
                'presentation_messages.py',
                'inventory_draft.py',
                'inventory_fields.py',
                'inventory_reference.py',
                'console_plans.py',
                'console_web.py',
                'console_transfer.py',
                'console_presentation.py',
            )
        ]
        paths += [
            app / 'assets' / name
            for name in (
                'catalog.json',
                'names.tsv',
                'font_coverage.json',
                'character_ark_types.json',
                'legacy_v028_reference.json',
                'legacy_v028_reference_manifest.json',
            )
        ]
        paths += list((app / 'assets/inventory').rglob('*'))
        paths += [app / 'assets/console/console_geometry.json']
        paths += [ROOT / 'web/console_adapter.py']
        paths += [ROOT / 'web/adapter.py']
        if (ROOT / 'web/storage_adapter.py').exists():
            paths += [ROOT / 'web/storage_adapter.py']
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
    if ci:
        import importlib.util
        import importlib.metadata

        # Native controller dependency for its two unchanged adoption regressions.
        # CI only: production uses the thin Worker/IndexedDB scheduling boundary.
        with zipfile.ZipFile(
            destination / 'qa.zip', 'a', zipfile.ZIP_DEFLATED
        ) as archive:
            archive.write(
                app / 'persistence.py', 'src/nte_gear_optimizer_app/persistence.py'
            )
        # Test tooling stays in qa.zip; never in production python.zip/runtime.
        with zipfile.ZipFile(
            destination / 'qa.zip', 'a', zipfile.ZIP_DEFLATED
        ) as archive:
            for name in (
                'pytest',
                '_pytest',
                'py',  # pytest's installed py.py compatibility shim
                'pluggy',
                'iniconfig',
                'packaging',
                'pygments',
                'colorama',
            ):
                spec = importlib.util.find_spec(name)
                if spec is None:
                    raise RuntimeError('Missing pinned CI QA dependency: ' + name)
                path = Path(spec.origin)
                base = path.parent if path.name == '__init__.py' else path
                for source in sorted(base.rglob('*')) if base.is_dir() else [base]:
                    if (
                        source.is_file()
                        and '__pycache__' not in source.parts
                        and source.suffix != '.pyc'
                    ):
                        archive.write(
                            source,
                            'vendor/' + name + '/' + source.relative_to(base).as_posix()
                            if base.is_dir()
                            else 'vendor/' + source.name,
                        )
            for name in (
                'pytest',
                'pluggy',
                'iniconfig',
                'packaging',
                'pygments',
                'colorama',
            ):
                dist = importlib.metadata.distribution(name)
                for entry in dist.files or []:
                    if '.dist-info/' in str(entry) and not str(entry).endswith('.pyc'):
                        archive.write(
                            dist.locate_file(entry),
                            'vendor/' + str(entry).replace('\\', '/'),
                        )
    shutil.copyfile(
        ROOT / 'design/design_tokens.json', destination / 'design_tokens.json'
    )
    tokens = json.loads((ROOT / 'design/design_tokens.json').read_bytes())['colors']
    variables = (
        ':root{'
        + ';'.join(
            '--' + key.replace('_', '-') + ':' + value for key, value in tokens.items()
        )
        + '}\n'
    )
    css = destination / 'app.css'
    write(css, variables + css.read_text(encoding='utf-8'))
    # Subset only the new web derivative; original app font remains byte-identical.
    from fontTools import subset

    options = subset.Options()
    options.recalc_timestamp = False
    font = subset.load_font(str(app / 'assets/DejaVuSans.ttf'), options)
    characters = (
        set(range(0x20, 0x250)) | set(range(0x370, 0x400)) | set(range(0x2000, 0x2700))
    )
    for path in [
        *ROOT.joinpath('web').glob('*'),
        app / 'texts.py',
        app / 'assets/catalog.json',
        app / 'assets/legacy_v028_reference.json',
    ]:
        if path.is_file() and path.suffix in ('.py', '.js', '.json', '.html', '.css'):
            characters.update(map(ord, path.read_text(encoding='utf-8')))
    from font_glyphs import missing_catalog_glyphs

    glyph_report = missing_catalog_glyphs(
        font.getBestCmap() or {},
        {
            **json.loads((app / 'assets/catalog.json').read_bytes()),
            'Sets': [
                row
                for key, rows in json.loads(
                    (app / 'assets/inventory/catalogue_evidence.json').read_bytes()
                ).items()
                if key.endswith('_sets')
                for row in rows
            ],
        },
    )
    write(
        destination / 'MISSING_GLYPHS.json',
        json.dumps({'missing_display_names': glyph_report}, ensure_ascii=False),
    )
    if glyph_report:
        print(
            'Schrifthinweis: fehlende Zeichen in '
            + str(len(glyph_report))
            + ' Namen; siehe MISSING_GLYPHS.json. Namen bleiben unverändert.'
        )
    subsetter = subset.Subsetter(options=options)
    subsetter.populate(unicodes=characters)
    subsetter.subset(font)
    subset.save_font(font, str(destination / 'font.ttf'), options)
    write(
        destination / 'FONT_SUBSET.json',
        json.dumps(
            {
                'tool': 'fonttools==4.69.1',
                'source_sha256': sha(app / 'assets/DejaVuSans.ttf'),
                'unicode_ranges': 'Latin extended, Greek, punctuation/arrows/maths, actual UI/catalog characters',
                'requested_codepoints': sorted(characters),
            }
        ),
    )
    shutil.copyfile(app / 'assets/icons/kiwi_icon_512.svg', destination / 'kiwi.svg')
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
        destination.parent / (destination.name + '_headers.txt'),
        'Content-Security-Policy: '
        + CSP
        + '\nX-Content-Type-Options: nosniff\nReferrer-Policy: no-referrer\n',
    )
    core_hashes = {
        path.relative_to(destination).as_posix(): sha(path)
        for path in sorted(destination.rglob('*'))
        if path.is_file()
        and (
            path.parent.name == 'runtime'
            or path.name in ('build.json', 'python.zip', 'qa.zip')
        )
    }
    for filename in ('app.js', 'worker.js'):
        source = (destination / filename).read_text(encoding='utf-8')
        source = source.replace('__NTE_BUILD_COMMIT__', commit)
        source = source.replace(
            "'__NTE_CORE_HASHES__'", json.dumps(core_hashes, sort_keys=True)
        )
        (destination / filename).write_text(source, encoding='utf-8', newline='\n')
    manifest = {
        p.relative_to(destination).as_posix(): sha(p)
        for p in sorted(destination.rglob('*'))
        if p.is_file()
    }
    version = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
    service_worker = (ROOT / 'web/service-worker.js').read_text(encoding='utf-8')
    service_worker = (
        service_worker.replace('@@FILES@@', json.dumps(manifest, sort_keys=True))
        .replace('@@VERSION@@', version)
        .replace('@@CSP@@', json.dumps(CSP))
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
