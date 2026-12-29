"""Hosted CI: actual guide columns, footer and actionable provenance notice."""

from pathlib import Path
import os, sys, json

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
r = Path.cwd()
sys.path.insert(0, str(r / 'tools'))
sys.path.insert(0, str(r))
if len(sys.argv) == 1:
    import subprocess

    for size, font in [
        ('411x860', '1'),
        ('411x860', '1.1'),
        ('411x860', '1.15'),
        ('320x640', '1.3'),
    ]:
        subprocess.run([sys.executable, __file__, size, font], check=True, timeout=420)
    raise SystemExit(0)
source = r / 'ci/phase2d4/current_windows.py'
raw = source.read_text(encoding='utf-8').split('\napp = Probe()')[0]
raw = raw.replace("'build/d4_current_windows'", "'build/d5_guide_windows'")
namespace = {'__name__': '_d5_guide_probe', '__file__': str(source)}
exec(compile(raw, str(source), 'exec'), namespace)
Base, out = namespace['Probe'], namespace['out']
from kivy.uix.label import Label
from nte_gear_optimizer_app.guide_table_model import table_model
from nte_gear_optimizer_app.guide_table_widget import GuideTable
from nte_gear_optimizer_app.comparison_storage import (
    ComparisonStore,
    data_stamp,
    make_record,
)
from nte_gear_optimizer_app import texts as T

size, font = sys.argv[1:]


class Probe(Base):
    def scenarios(self):
        yield 0.6
        for character in ('ZERO', 'DAFFODILL'):
            self.vm.choose_character(character)
            self.vm.choose_profile(None)
            self.vm.step = 3
            self.vm.calculate()
            self.render()
            yield 0.4
            table = next(w for w in self.root.walk() if isinstance(w, GuideTable))
            expected = table_model(self.vm.catalog, character)
            assert table.model == expected
            assert len(expected['columns']) == 2
            header = table.widgets[('header', 0)]
            if size.startswith('411'):
                assert len(header.children) == 3, (
                    'GUIDE_COLUMNS_STACKED',
                    character,
                    font,
                    table.width,
                )
                assert not any(
                    key[0] == 'profile' and w.parent is not None
                    for key, w in table.widgets.items()
                    if isinstance(key, tuple)
                )
            texts = [w.text for w in table.walk(restrict=True) if isinstance(w, Label)]
            for row in expected['rows']:
                assert row['label'] in [s.replace('-\n', '-') for s in texts]
                for cell in row['cells']:
                    assert cell['value'] in texts
                    for key in ('note', 'source_note'):
                        if cell[key]:
                            assert cell[key] in texts
            for w in table.walk(restrict=True):
                if isinstance(w, Label):
                    assert w.texture_size[0] <= w.width + 1, (
                        'GUIDE_TEXT_CLIPPED',
                        w.text,
                        w.width,
                        w.texture_size,
                    )
            self.active_page['controls'][('card', 'guide')].export_to_png(
                str(out / ('guide_' + character + '.png'))
            )
            self.evidence.append(
                {
                    'case': 'GUIDE_ACTUAL_COLUMNS',
                    'character': character,
                    'size': size,
                    'font': font,
                    'header_columns': len(header.children),
                    'rows': len(expected['rows']),
                }
            )
        self.vm.step = 0
        self.render()
        yield 0.4
        for b in (self.back_button, self.next_button):
            assert b.texture_size[0] <= b.width + 1, (
                'FOOTER_WIDTH',
                b.text,
                b.width,
                b.texture_size,
            )
            assert b.texture_size[1] <= b.height + 1, (
                'FOOTER_HEIGHT',
                b.text,
                b.height,
                b.texture_size,
            )
            assert b.y >= 0 and b.top <= self.root.height
        self.root.export_to_png(str(out / 'footer.png'))
        old = json.loads((r / 'data/patch_1_6_r1/base_catalog_2d2.json').read_bytes())
        store = ComparisonStore(
            out / 'foreign_store', self.vm.catalog, 'SYNTHETIC_CI_ONLY'
        )
        store.current = make_record(self.vm, 'SYNTHETIC_CI_ONLY', data_stamp(old))
        self.persistence.store = store
        self.settings_menu.refresh_integrity_notice()
        yield 0.4
        button = self.data_stamp_notice
        assert button.parent is self.root_box and not button.disabled
        assert button.texture_size[0] <= button.width + 1
        assert button.texture_size[1] <= button.height + 1
        self.root.export_to_png(str(out / 'actionable_old_stamp.png'))
        # A new SDL process may start with mouse_pos=(0,0) while the OS cursor
        # still sits at the previous process's identical button centre. A real
        # preparatory move ensures WM_MOUSEMOVE exists before the sole click.
        from types import SimpleNamespace

        probe = SimpleNamespace(
            center_x=button.center_x + 12,
            center_y=button.center_y,
            to_window=button.to_window,
        )
        namespace['ns']['native_button'](probe, None)
        yield 0.1
        self.click(button)
        yield from self.wait_click(
            lambda: bool(
                self.active_debug and 'Übernahme bestätigen' in self.active_debug[1]
            ),
            'old-stamp confirmation',
        )
        assert self.active_debug and 'Übernahme bestätigen' in self.active_debug[1]
        self.evidence.append(
            {
                'case': 'FOOTER_AND_STAMP_ACTION',
                'size': size,
                'font': font,
                'status': 'PASS',
            }
        )


app = Probe()
app.run()
assert app.result['status'] == 'PASS', app.result
