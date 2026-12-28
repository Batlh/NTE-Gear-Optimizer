"""Hosted CI only: unchanged source checkout, real stores and rendered geometry."""

from pathlib import Path
import os, sys, json

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
r = Path.cwd()
sys.path.insert(0, str(r / 'src'))
source = r / 'tools/a3_desktop_fields.py'
out = r / 'build/d4_geometry_baseline'
out.mkdir(parents=True, exist_ok=False)
raw = source.read_text(encoding='utf-8').split('\napp = FieldProbe()')[0]
raw = raw.replace(
    "Config.set('graphics', 'width', '900')", "Config.set('graphics', 'width', '412')"
)
raw = raw.replace(
    "Config.set('graphics', 'height', '700' if sys.platform == 'win32' else '850')",
    "Config.set('graphics', 'height', '860')",
)
raw = raw.replace(
    'out = Path(sys.argv[1])\nout.mkdir(parents=True, exist_ok=False)',
    'out = Path(' + repr(str(out)) + ')',
)
ns = {'__file__': str(source), '__name__': '_d4_geometry'}
exec(compile(raw, str(source), 'exec'), ns)
from nte_gear_optimizer_app.comparison_storage import (
    ComparisonStore,
    make_record,
    envelope,
    data_stamp,
    canonical,
)
from nte_gear_optimizer_app.viewmodel import ComparisonViewModel
from nte_gear_optimizer_app.inventory_canonical import seal

Base = ns['FieldProbe']


class GeometryProbe(Base):
    def scenarios(self):
        yield 0.7
        old = json.loads((r / 'data/patch_1_6_r1/base_catalog_2d2.json').read_bytes())
        for count in (0, 3, 12):
            directory = out / ('store_' + str(count))
            directory.mkdir()
            vm = ComparisonViewModel(self.vm.catalog)
            vm.choose_character('AKANE')
            rows = [
                make_record(vm, 'Synthetic ' + str(i), data_stamp(old))
                for i in range(count)
            ]
            store = ComparisonStore(directory, self.vm.catalog, 'CI geometry')
            store.path.parent.mkdir(parents=True, exist_ok=True)
            store.path.write_bytes(
                canonical(envelope(rows, data_stamp(old), 'CI geometry'))
            )
            store.load()
            assert len(store.records) == count
            self.persistence.store = store
            self.settings_menu.refresh_notice()
            self.render()
            yield 0.7
            self.root.export_to_png(str(out / ('main_' + str(count) + '.png')))
            self.evidence.append(
                {
                    'case': 'T-M03',
                    'foreign_records': count,
                    'window': list(ns['Window'].size),
                    'content_height': self.scroll.height,
                    'notice_height': self.persistence_notice.height,
                    'integrity_height': self.integrity_notice.height,
                    'notice_lines': len(self.persistence.status()),
                    'head': os.environ.get('BASELINE_SHA'),
                    'meaning': 'Real old-stamp records loaded by unchanged product; screenshot after layout settles.',
                }
            )
        assert (
            self.evidence[-1]['content_height'] < self.evidence[-3]['content_height']
        ), 'Required baseline symptom not reproduced'


app = GeometryProbe()
app.run()
assert app.result['status'] == 'PASS', app.result
