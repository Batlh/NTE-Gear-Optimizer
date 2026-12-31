"""Hosted real inventory/menu/list taps; load, preparation and wait separated."""

from pathlib import Path
import functools, hashlib, json, os, sys, time, shutil

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
ROOT, OUT, FIXTURES = map(Path, sys.argv[1:4])
source = Path(__file__).with_name('benchmark_windows.py')
raw = source.read_text(encoding='utf-8').split('\napp = Probe()')[0]
sys.argv = [str(source), str(ROOT), str(OUT), str(FIXTURES), 'load']
ns = {'__file__': str(source), '__name__': '_d5c_load'}
exec(compile(raw, str(source), 'exec'), ns)
Base, Window = ns['Probe'], ns['Window']
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.inventory_cards import CardIndex

ACTIVE = None


def measure(cls, name, section):
    original = getattr(cls, name)

    @functools.wraps(original)
    def wrapped(self, *args, **kwargs):
        started = time.perf_counter()
        try:
            return original(self, *args, **kwargs)
        finally:
            if ACTIVE is not None:
                ACTIVE.load_sections.append(
                    {'section': section, 'start': started, 'end': time.perf_counter()}
                )

    setattr(cls, name, wrapped)


measure(InventoryStore, 'load', 'load_validate_only')
measure(CardIndex, 'warm', 'legacy_bulk_card_preparation')
measure(CardIndex, 'get', 'card_get')


class Probe(Base):
    def seed(self, group):
        source = Path(os.environ['NTE_D5C_PREVIOUS_STORE'])
        assert source.is_dir()
        destination = Path(self.user_data_dir)
        assert all(
            not (destination / p.relative_to(source)).exists()
            for p in source.rglob('*')
            if p.is_file()
        )
        shutil.copytree(source, destination, dirs_exist_ok=True)
        self.previous_files = {
            p.relative_to(self.user_data_dir).as_posix(): hashlib.sha256(
                p.read_bytes()
            ).hexdigest()
            for p in Path(self.user_data_dir).rglob('*')
            if p.is_file()
        }
        self.fixture_hashes['A'] = hashlib.sha256(
            (FIXTURES / 'A.json').read_bytes()
        ).hexdigest()

    def build(self):
        global ACTIVE
        ACTIVE = self
        self.load_sections = []
        self.wait_samples = []
        self.waiting = None
        return super().build()

    def on_start(self):
        super().on_start()
        Window.flip = self.load_flip
        Window.bind(on_touch_down=self.load_touch)

    def load_touch(self, window, touch):
        if self.waiting is not None and self.waiting['touch'] is None:
            self.waiting['touch'] = time.perf_counter()
            prep = getattr(self.inventory_menu, 'card_preparer', None)
            self.waiting['preparation_at_tap'] = (
                prep.snapshot() if prep is not None else None
            )

    def load_flip(self, *args, **kwargs):
        p = self.waiting
        match = False
        if p is not None and p['touch'] is not None:
            if p['kind'] == 'menu':
                match = bool(
                    self.active_debug
                    and 'Konsole planen' in self.active_debug[1]
                    and all(
                        b.texture is not None and b.texture.id > 0
                        for b in self.active_debug[1].values()
                    )
                )
            elif self.active_selector:
                s = self.active_selector[2]
                match = (
                    hasattr(s, 'cards')
                    and len(s.entries) == 700
                    and len(s.cards) == 700
                    and bool(s.rendered_rows())
                )
                if match:
                    for ident, _, row in s.rendered_rows():
                        match &= bool(
                            row.parts['title'].texture is not None
                            and row.parts['title'].texture.id > 0
                            and row.parts['title']._label.text
                            == s.cards[ident]['title']
                        )
        result = self.original_flip(*args, **kwargs)
        if match:
            p['output_ms'] = (time.perf_counter() - p['touch']) * 1000
            self.wait_samples.append(p)
            self.waiting = None
        return result

    def tap_button(self, name, kind=None):
        yield from self.wait(
            lambda: self.active_debug and name in self.active_debug[1], name
        )
        b = self.active_debug[1][name]
        x, y = b.to_window(b.center_x, b.center_y)
        if kind:
            self.waiting = {'kind': kind, 'touch': None}
        yield from self.tap(x, y)
        if kind:
            yield from self.wait(
                lambda: self.waiting is None, 'First complete ' + kind + ' frame', 60
            )

    def scenarios(self):
        yield 0.3
        b = self.settings_button
        x, y = b.to_window(b.center_x, b.center_y)
        yield from self.tap(x, y)
        yield from self.tap_button('Inventar', 'menu')
        yield from self.tap_button('Module')
        yield from self.tap_button('Aktive Stücke', 'list700')
        expected = {
            r['id']: r['checksum']
            for r in json.loads((FIXTURES / 'A.json').read_bytes())
        }
        assert {
            r['id']: r['checksum'] for r in self.inventory_menu.store.records
        } == expected
        assert not self.inventory_menu.store.notices
        changed_old_files = [
            name
            for name, sha in self.previous_files.items()
            if hashlib.sha256(
                (Path(self.user_data_dir) / name).read_bytes()
            ).hexdigest()
            != sha
        ]
        assert all(
            Path(name).name in {'inventory.json', 'inventory.json.bak'}
            for name in changed_old_files
        ), changed_old_files
        prep = getattr(self.inventory_menu, 'card_preparer', None)
        self.result_extra = {
            'wait_samples': self.wait_samples,
            'load_sections': self.load_sections,
            'reported_load_ms': self.inventory_menu.last_load_ms,
            'preparation_before_pause': prep.snapshot() if prep is not None else None,
            'fixture_checksums_unchanged': True,
            'previous_2D5B_store_loaded': True,
            'changed_old_files': changed_old_files,
            'new_notices': 0,
        }
        if prep is not None:
            # Lifecycle calls are test setup, not fabricated touch gestures.
            self.inventory_menu.suspend()
            assert prep.cancelled and prep.event is None
            self.inventory_menu.resume()
            assert not prep.cancelled
            # Force pending work at genuine shutdown without changing any record.
            prep.start(self.inventory_menu.store.records, self.vm.catalog, 'de')
            assert prep.cursor == 0 and prep.event is not None

    def finish(self):
        self.result.update(getattr(self, 'result_extra', {}))
        Window.unbind(on_touch_down=self.load_touch)
        super().finish()


app = Probe()
app.run()
result = json.loads((OUT / 'result.json').read_bytes())
prep = getattr(app.inventory_menu, 'card_preparer', None)
result['stop_preparation_cancelled'] = (
    prep.cancelled and prep.event is None if prep is not None else None
)
if prep is not None:
    assert result['stop_preparation_cancelled']
(OUT / 'result.json').write_text(
    json.dumps(result, indent=2) + '\n', encoding='utf-8', newline='\n'
)
assert result['status'] == 'PASS', 'See retained load/menu/list result.json'
