"""Hosted real-pointer E01 clear/return regression on the supplied source."""

from pathlib import Path
import hashlib, json, os, sys

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
ROOT, OUT = map(lambda s: Path(s).resolve(), sys.argv[1:3])
os.chdir(ROOT)
os.environ.update(KIVY_METRICS_DENSITY='1', KIVY_METRICS_FONTSCALE='1')
sys.path[:0] = [
    str(ROOT / 'src'),
    str(ROOT / 'tools'),
    str(ROOT / 'tests'),
    str(ROOT / 'ci/phase2d5c'),
]
source = ROOT / 'tools/d1_console_windows.py'
sys.argv = [str(source), '411x860', '1']
raw = source.read_text(encoding='utf-8').split('\napp = ConsoleProbe()')[0]
raw = raw.replace('build/d1_console_windows', (OUT / 'helpers').as_posix())
ns = {'__file__': str(source), '__name__': '_e01_pointer_helpers'}
exec(compile(raw, str(source), 'exec'), ns)
Base, C = ns['ConsoleProbe'], ns['C']
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
from nte_gear_optimizer_app.inventory_cards import card_parts
from test_d5c_card_reuse import stock, uncached


def prepare(directory):
    catalog = load_extended_catalog()
    data = stock(catalog, 'B')
    InventoryStore(directory, catalog, 'SYNTHETIC').commit(records=data)
    C.ConsolePlanStore(directory).put(C.new_plan('AKANE', 'Synthetic console'))


ns['prepare'] = prepare


class Probe(Base):
    def oracle(self, case):
        con = self.inventory_menu.console
        data = self.inventory_menu.store.records
        archived = self.inventory_menu.store.archived
        rows = C.module_rows(
            con.plan, data, archived, con.shape_filter, con.type_filter
        )
        entries, cards = uncached(
            rows, self.vm.catalog, data, archived, con.plan, con.selected
        )
        actual = list(con.selector.entries)
        problems = []
        if actual != entries:
            problems.append('all_row_texts')
        if con.presentation.cards != cards:
            problems.append('all_cards')
        drawn = []
        for identifier, _, widget in con.selector.rendered_rows():
            expected = card_parts(cards[identifier])
            measured = {name: part.text for name, part in widget.parts.items()}
            if expected != measured:
                problems.append('drawn_parts:' + identifier)
            drawn.append(
                {
                    'id': identifier,
                    'parts': measured,
                    'pos': list(widget.pos),
                    'size': list(widget.size),
                    'heights': {
                        key: label.height for key, label in widget.parts.items()
                    },
                }
            )
        if case.startswith('CLEARED') and not con.footer.text.startswith('Geleert'):
            problems.append('clear_footer')
        self.samples.append(
            {
                'case': case,
                'mismatches': problems,
                'footer': con.footer.text,
                'row_count': len(rows),
                'placements': len(con.plan['placements']),
                'drawn': drawn,
                'scroll_y': con.selector.scroll_y,
                'row_height': con.selector.stride,
            }
        )
        self.capture_view(OUT, case)

    def place_one(self, drag=False, exclude=()):
        con = self.inventory_menu.console

        def visible(widget):
            x, y = con.selector.to_widget(
                *widget.to_window(widget.center_x, widget.center_y), relative=True
            )
            return 8 < x < con.selector.width - 8 and 8 < y < con.selector.height - 8

        entry = next(
            (
                x
                for x in con.selector.rendered_rows()
                if visible(x[2])
                and x[0] not in exclude
                and not C.placement(con.plan, x[0])
                and C.possible_places(con.plan, x[0], con.row_by_id[x[0]]['shape_id'])
            ),
            None,
        )
        if entry is None:
            remaining = next(
                (
                    r
                    for r in C.module_rows(
                        con.plan,
                        self.inventory_menu.store.records,
                        self.inventory_menu.store.archived,
                        con.shape_filter,
                        con.type_filter,
                    )
                    if r['record']['id'] not in exclude
                    and not C.placement(con.plan, r['record']['id'])
                    and r['fits']
                ),
                None,
            )
            if remaining is None:
                return False
            identifier = remaining['record']['id']
            con.selector.restore_anchor((identifier, 0))
            yield 0.3
            entry = next(x for x in con.selector.rendered_rows() if x[0] == identifier)
        identifier, _, widget = entry
        shape = con.row_by_id[identifier]['shape_id']
        anchor = C.possible_places(con.plan, identifier, shape)[0]
        cell = min(C.occupied(shape, *anchor))
        if drag:
            start = widget.to_window(widget.center_x, widget.center_y)
            # List preview is deliberately above the finger, unlike grid taps.
            from kivy.metrics import dp

            x, y = self.cell(*anchor)
            unit = con.board.width / 5
            height = (
                max(row for row, col in C.geometry()['shapes'][shape]['cells']) * unit
            )
            yield from self.drag(start, (x, y - height - dp(48) + unit / 2))
        else:
            self.click(widget)
            yield from self.wait(
                lambda: con.selected == identifier, 'Selected actual card'
            )
            yield from self.tap_point(*self.cell(*cell))
        yield from self.wait(
            lambda: C.placement(con.plan, identifier) is not None,
            'Placement from OS release',
        )
        yield 0.2
        return True

    def clear(self):
        con = self.inventory_menu.console
        self.click(con.plan_button)
        yield 0.2
        yield from self.action('Alles leeren')
        yield from self.action('Leeren bestätigen')
        yield from self.wait(
            lambda: con.popup is not None and not con.plan['placements'],
            'Clear confirmation complete',
        )
        yield 0.3

    def scenarios(self):
        self.samples = []
        OUT.mkdir(parents=True, exist_ok=True)
        yield 0.4
        self.click(self.settings_button)
        yield 0.2
        yield from self.action('Inventar')
        yield from self.wait(
            lambda: self.inventory_menu.store is not None, 'Inventory loaded', 60
        )
        yield from self.action('Konsole planen')
        con = self.inventory_menu.console
        yield from self.wait(
            lambda: con.popup is not None and con.selector.rows, 'Console loaded'
        )
        assert len(con.selector.entries) == 700
        yield from self.place_one()
        yield from self.clear()
        self.oracle('CLEARED_ONE')
        self.click(con.plan_button)
        yield 0.2
        yield from self.action('Zurück zum Inventar')
        yield from self.action('Konsole planen')
        yield 0.3
        self.oracle('REENTER_AFTER_ONE')
        for i in range(10):
            if not (yield from self.place_one(drag=True)):
                break
        assert con.plan['placements'], 'Drag fixture did not place a module'
        assert not any(
            row['fits'] and not C.placement(con.plan, row['record']['id'])
            for row in C.module_rows(
                con.plan,
                self.inventory_menu.store.records,
                self.inventory_menu.store.archived,
            )
        ), 'Drag fixture stopped while another module still fits'
        dragged_ids = {p['item_id'] for p in con.plan['placements']}
        yield from self.clear()
        self.oracle('CLEARED_DRAG')
        self.click(con.plan_button)
        yield 0.2
        yield from self.action('Zurück zum Inventar')
        yield from self.action('Konsole planen')
        yield 0.3
        self.oracle('REENTER_AFTER_CLEAR')
        yield from self.place_one(exclude=dragged_ids)
        placed = con.plan['placements'][-1]['item_id']
        con.remove(placed)
        yield 0.3
        self.oracle('PLACE_REMOVE_AFTER_DRAG_CLEAR')
        if hasattr(self, 'extra_scenarios'):
            yield from self.extra_scenarios()
        result = {
            'source': str(ROOT),
            'font_requested': 1.0,
            'font_readback': __import__(
                'kivy.metrics', fromlist=['Metrics']
            ).Metrics.fontscale,
            'test_sha256': hashlib.sha256(Path(__file__).read_bytes())
            .hexdigest()
            .upper(),
            'extra_test_sha256': getattr(self, 'extra_test_sha256', None),
            'cases': self.samples,
            'failures': sum(bool(x['mismatches']) for x in self.samples),
        }
        (OUT / 'RESULT.json').write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + '\n',
            encoding='utf-8',
            newline='\n',
        )
        assert result['failures'] == 0, result


app = Probe()
app.run()
assert app.result['status'] == 'PASS', app.result
