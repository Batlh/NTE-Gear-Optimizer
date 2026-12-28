"""Hosted CI only: current geometry, actual guide widgets and source-only synthetic update."""

from pathlib import Path
import os, sys, json, time, subprocess

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
r = Path.cwd()
metadata = r / 'BUILD_METADATA.json'
if not metadata.exists():
    metadata.write_text(
        json.dumps(
            {
                'test_build': True,
                'commit': os.environ['GITHUB_SHA'],
                'app_version': '0.29.0 Phase 2D-4 (CI)',
            }
        )
        + '\n',
        encoding='utf-8',
        newline='\n',
    )
if len(sys.argv) == 1:
    codes = []
    for size in ('412x860', '320x640', '1280x800'):
        for font in ('1', '1.3'):
            codes.append(
                subprocess.run(
                    [sys.executable, __file__, size, font], check=False, timeout=420
                ).returncode
            )
    assert codes == [0] * 6, codes
    raise SystemExit(0)
size, font = sys.argv[1:]
w, h = size.split('x')
os.environ.update(KIVY_METRICS_DENSITY='1', KIVY_METRICS_FONTSCALE=font)
sys.path.insert(0, str(r / 'src'))
source = r / 'tools/a3_desktop_fields.py'
out = r / 'build/d4_current_windows' / f'{size}_{font}'
out.mkdir(parents=True, exist_ok=False)
raw = source.read_text(encoding='utf-8').split('\napp = FieldProbe()')[0]
raw = raw.replace(
    "Config.set('graphics', 'width', '900')", f"Config.set('graphics', 'width', '{w}')"
)
raw = raw.replace(
    "Config.set('graphics', 'height', '700' if sys.platform == 'win32' else '850')",
    f"Config.set('graphics', 'height', '{h}')",
)
raw = raw.replace(
    'out = Path(sys.argv[1])\nout.mkdir(parents=True, exist_ok=False)',
    'out = Path(' + repr(str(out)) + ')',
)
ns = {'__file__': str(source), '__name__': '_d4_current'}
exec(compile(raw, str(source), 'exec'), ns)
from kivy.uix.label import Label
from nte_gear_optimizer_app.comparison_storage import (
    ComparisonStore,
    make_record,
    envelope,
    data_stamp,
    canonical,
)
from nte_gear_optimizer_app.viewmodel import ComparisonViewModel
from nte_gear_optimizer_app.guide_table_model import table_model
from nte_gear_optimizer_app.guide_table_widget import GuideTable

Base = ns['FieldProbe']


class Probe(Base):
    def scenarios(self):
        yield 0.7
        if size in {'412x860', '320x640'}:
            older = json.loads(
                (r / 'data/patch_1_6_r1/base_catalog_2d2.json').read_bytes()
            )
            heights = []
            for count in (0, 3, 12, 1000):
                directory = out / ('store_' + str(count))
                directory.mkdir()
                vm = ComparisonViewModel(self.vm.catalog)
                vm.choose_character('AKANE')
                rows = [
                    make_record(vm, 'Synthetic ' + str(i), data_stamp(older))
                    for i in range(count)
                ]
                store = ComparisonStore(directory, self.vm.catalog, 'CI geometry')
                store.path.parent.mkdir(parents=True, exist_ok=True)
                store.path.write_bytes(
                    canonical(envelope(rows, data_stamp(older), 'CI geometry'))
                )
                store.load()
                assert len(store.records) == count
                self.persistence.store = store
                self.settings_menu.refresh_notice()
                self.render()
                yield 0.4
                heights.append(self.scroll.height)
                self.root.export_to_png(str(out / f'main_{count}.png'))
                self.evidence.append(
                    {
                        'case': 'T-M03_AFTER',
                        'foreign_records': count,
                        'content_height': self.scroll.height,
                        'notice_height': self.persistence_notice.height,
                        'integrity_height': self.integrity_notice.height,
                    }
                )
            if size == '412x860' and font == '1':
                assert heights[0] >= 285 + 80, heights
            assert max(heights) - min(heights) < 2, heights
        targets = [(None, None)] + [
            (char, None)
            for char in ('ZERO', 'AKANE', 'NITSA', 'CHAOS', 'ZANKOU', 'DAFFODILL')
        ]
        if size == '412x860' and font == '1':
            targets.extend(
                (p['CharacterID'], p['BuildProfileID'])
                for p in self.vm.catalog['Profiles']
            )
        if any(
            c['CharacterID'] == 'SYNTHETIC_CHARACTER'
            for c in self.vm.catalog['Characters']
        ):
            targets = [
                ('SYNTHETIC_CHARACTER', None),
                ('SYNTHETIC_CHARACTER', 'SYNTHETIC_PROFILE'),
            ]
        for character, profile in targets:
            self.vm.choose_character(character)
            self.vm.choose_profile(profile)
            self.vm.step = 3
            started = time.perf_counter()
            self.vm.calculate()
            self.render()
            yield 0.3
            table = next(w for w in self.root.walk() if isinstance(w, GuideTable))
            expected = table_model(self.vm.catalog, character, profile)
            assert table.model == expected
            texts = [w.text for w in table.walk(restrict=True) if isinstance(w, Label)]
            for row in expected['rows']:
                assert row['label'] in texts
                for cell in row['cells']:
                    assert cell['value'] in texts, (character, profile, cell, texts)
                    if cell['note']:
                        assert cell['note'] in texts
                    if cell['source_note']:
                        assert cell['source_note'] in texts
            assert all(note in texts for note in expected['notes'])
            assert table.height >= table.minimum_height - 1
            clipped = [
                {'text': w.text, 'width': w.width, 'texture': list(w.texture_size)}
                for w in table.walk(restrict=True)
                if isinstance(w, Label) and w.texture_size[0] > w.width + 1
            ]
            assert not clipped, (character, profile, clipped)
            if profile is None:
                self.root.export_to_png(str(out / f'guide_{character}.png'))
                card = self.active_page['controls'][('card', 'guide')]
                card.export_to_png(str(out / f'guide_card_{character}.png'))
            self.evidence.append(
                {
                    'case': 'GUIDE_RENDERED',
                    'character': character,
                    'profile': profile,
                    'size': size,
                    'font': font,
                    'rows': len(expected['rows']),
                    'columns': len(expected['columns']),
                    'render_to_settled_ms': round(
                        (time.perf_counter() - started) * 1000, 3
                    ),
                    'endpoint': 'includes explicit 300ms layout wait; not a pure render performance claim',
                }
            )

        if any(
            c['CharacterID'] == 'SYNTHETIC_CHARACTER'
            for c in self.vm.catalog['Characters']
        ):
            self.vm.choose_character('SYNTHETIC_CHARACTER')
            self.vm.choose_ark('SYNTHETIC_ARK')
            self.vm.step = 0
            self.render()
            yield 0.3
            choices = [
                entry for spec in self.selector_specs.values() for entry in spec[0]
            ]
            assert any(identifier == 'SYNTHETIC_CHARACTER' for _, identifier in choices)
            assert any(
                identifier == 'SYNTHETIC_ARK' and '<Test> & # Ark' in label
                for label, identifier in choices
            )
            assert any(
                '<Test> & # Ark' in w.text
                for w in self.root.walk()
                if hasattr(w, 'text')
            )
            self.root.export_to_png(str(out / 'synthetic_selectable_literal_ark.png'))
            self.evidence.append(
                {
                    'case': 'SYNTHETIC_NATIVE_SELECTIONS',
                    'status': 'PASS',
                    'code_unchanged': True,
                }
            )
        if (
            size == '412x860'
            and font == '1'
            and not any(
                c['CharacterID'] == 'SYNTHETIC_CHARACTER'
                for c in self.vm.catalog['Characters']
            )
        ):
            self.inventory_menu.menu()
            deadline = time.perf_counter() + 120
            while not self.inventory_menu.store or not self.active_debug:
                assert time.perf_counter() < deadline, 'Inventory did not load'
                yield 0.1
            assert self.inventory_menu.store.different_stamp_count() == 2000
            self.click(self.active_debug[1]['Alle auf aktuellen Datenstand übernehmen'])
            yield 0.3
            observed = []

            def feedback(*_):
                if self.active_debug:
                    texts = [
                        w.text
                        for w in self.active_debug[0].walk()
                        if isinstance(w, Label)
                    ]
                    if any('Wird übernommen' in text for text in texts):
                        observed.append(time.perf_counter())

            ns['Window'].bind(on_flip=feedback)
            self.click(self.active_debug[1]['Übernahme bestätigen'])
            yield 0.2
            if self.active_debug:
                self.active_debug[0].export_to_png(str(out / 'adoption_progress.png'))
            deadline = time.perf_counter() + 120
            while self.inventory_menu.store.different_stamp_count():
                assert time.perf_counter() < deadline, 'Adoption did not finish'
                yield 0.1
            yield 0.2
            ns['Window'].unbind(on_flip=feedback)
            assert observed, 'No presented progress frame'
            texts = [
                w.text for w in self.active_debug[0].walk() if isinstance(w, Label)
            ]
            assert '2000 Stücke übernommen' in texts, texts
            self.active_debug[0].export_to_png(str(out / 'adoption_complete.png'))
            self.click(self.active_debug[1]['Zurück'])
            yield 0.25
            assert (
                'Alle auf aktuellen Datenstand übernehmen' not in self.active_debug[1]
            )
            self.evidence.append(
                {
                    'case': 'ADOPT_2000_VISIBLE',
                    'count': 2000,
                    'presented_progress_frames': len(observed),
                    'zero_action_absent': True,
                }
            )
            from nte_gear_optimizer_app import inventory_store as storage_module
            from nte_gear_optimizer_app.inventory_canonical import seal
            from copy import deepcopy

            rows = deepcopy(self.inventory_menu.store.records)
            for row in rows:
                row['data_stamp'] = data_stamp(older)
                row.update(seal(row))
            self.inventory_menu.store.commit(records=rows)
            pointer = self.inventory_menu.store.path.read_bytes()
            original_write = storage_module.atomic_write

            def fail_pointer(path, payload):
                if path == self.inventory_menu.store.path:
                    raise OSError('Synthetischer Schreibfehler')
                return original_write(path, payload)

            storage_module.atomic_write = fail_pointer
            try:
                self.inventory_menu.confirm_adopt_all()
                yield 0.2
                self.click(self.active_debug[1]['Übernahme bestätigen'])
                deadline = time.perf_counter() + 120
                while True:
                    texts = (
                        [
                            w.text
                            for w in self.active_debug[0].walk()
                            if isinstance(w, Label)
                        ]
                        if self.active_debug
                        else []
                    )
                    if any('Übernahme nicht abgeschlossen.' in text for text in texts):
                        break
                    assert time.perf_counter() < deadline, 'No visible failure result'
                    yield 0.1
                assert self.inventory_menu.store.path.read_bytes() == pointer
                assert self.inventory_menu.store.records == rows
                self.active_debug[0].export_to_png(str(out / 'adoption_failure.png'))
                self.evidence.append(
                    {
                        'case': 'ADOPT_ATOMIC_FAILURE_VISIBLE',
                        'status': 'PASS',
                        'unchanged_pointer_and_records': True,
                    }
                )
            finally:
                storage_module.atomic_write = original_write


app = Probe()
if (
    size == '412x860'
    and font == '1'
    and not any(
        c['CharacterID'] == 'SYNTHETIC_CHARACTER' for c in app.vm.catalog['Characters']
    )
):
    sys.path.insert(0, str(r / 'tools'))
    from d1_prepare_fixture import prepare
    from nte_gear_optimizer_app.inventory_store import InventoryStore
    from nte_gear_optimizer_app.inventory_canonical import seal

    prepare(Path(app.user_data_dir))
    store = InventoryStore(
        app.user_data_dir, app.vm.catalog, 'Synthetic UI fixture'
    ).load()
    older = json.loads((r / 'data/patch_1_6_r1/base_catalog_2d2.json').read_bytes())
    rows = store.records
    for row in rows:
        row['data_stamp'] = data_stamp(older)
        row.update(seal(row))
    store.commit(records=rows)
app.run()
assert app.result['status'] == 'PASS', app.result
