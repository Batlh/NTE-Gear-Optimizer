"""Hosted OS clicks and actual console modal images at contractual font sizes."""

from pathlib import Path
import os, sys

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
os.environ['KIVY_METRICS_FONTSCALE'] = sys.argv[2]
os.environ['KIVY_METRICS_DENSITY'] = '1'
source = Path('tools/d1_console_windows.py').resolve()
sys.path.insert(0, str(source.parent))
raw = source.read_text(encoding='utf-8').split('\napp = ConsoleProbe()')[0]
raw = raw.replace(
    "base = root / 'build/d1_console_windows'",
    "base = root / 'build/d5d_console_images'",
)
ns = {'__file__': str(source), '__name__': '_d5d_console_images'}
exec(compile(raw, str(source), 'exec'), ns)
Base, C, out = ns['ConsoleProbe'], ns['C'], ns['out']


class Probe(Base):
    def scenarios(self):
        yield 0.5
        self.click(self.settings_button)
        yield 0.2
        yield from self.action('Inventar')
        yield from self.wait(
            lambda: self.inventory_menu.store is not None, 'Inventory ready', 60
        )
        yield from self.action('Konsole planen')
        console = self.inventory_menu.console
        yield from self.wait(
            lambda: console.popup is not None and console.selector.rows,
            'Console visible',
        )
        entry = next(
            row
            for row in console.selector.rendered_rows()
            if C.possible_places(
                console.plan, row[0], console.row_by_id[row[0]]['shape_id']
            )
        )
        identifier, _, widget = entry
        shape = console.row_by_id[identifier]['shape_id']
        anchor = C.possible_places(console.plan, identifier, shape)[0]
        cell = min(C.occupied(shape, *anchor))
        self.click(widget)
        yield from self.wait(
            lambda: console.selected == identifier, 'Module selected by actual pointer'
        )
        yield from self.tap_point(*self.cell(*cell))
        yield from self.wait(
            lambda: C.placement(console.plan, identifier) is not None,
            'Placed by released OS click',
        )
        yield from self.tap_point(*self.cell(*cell))
        yield from self.action('Aus Plan entfernen')
        yield from self.wait(
            lambda: (
                console.popup is not None
                and C.placement(console.plan, identifier) is None
            ),
            'Removed by actual menu action',
        )
        assert console.notice == 'Entfernt'
        assert console.footer.text.startswith('Entfernt')
        yield 0.2
        self.capture_view(out, 'console_after_remove')
        self.evidence.append(
            {
                'case': 'C01_REMOVED_FOOTER_AND_MODAL_IMAGE',
                'status': 'PASS',
                'font': ns['font'],
                'size': ns['size'],
                'image': 'modal_console_after_remove.png',
                'endpoint': 'Hosted UI/modal canvas after actual OS release; not physical display timing',
            }
        )


app = Probe()
app.run()
assert app.result['status'] == 'PASS', app.result
