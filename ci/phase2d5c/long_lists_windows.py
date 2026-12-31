"""Hosted Ark/cartridge recycled rows: longest bound German names, open/back."""

from pathlib import Path
import hashlib, json, os, sys

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
root = Path.cwd()
size, font = sys.argv[1:]
source = Path(__file__).with_name('middle_windows.py')
raw = source.read_text(encoding='utf-8').split('\napp = Probe()')[0]
raw = raw.replace('build/d5c_middle', 'build/d5c_long_lists')
ns = {'__file__': str(source), '__name__': '_d5c_long_lists'}
exec(compile(raw, str(source), 'exec'), ns)
Base, Window = ns['Probe'], ns['Window']
from nte_gear_optimizer_app.inventory_draft import new_record, fact
from nte_gear_optimizer_app.inventory_canonical import seal
from nte_gear_optimizer_app.inventory_cards import card
from nte_gear_optimizer_app.inventory_codec import validate_record, evidence
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.viewmodel import ComparisonViewModel
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
from nte_gear_optimizer_app.game_names import select_language


class Probe(Base):
    def seed(self, group):
        select_language('de')
        catalog = ComparisonViewModel(load_extended_catalog()).catalog
        records = []
        number = 200000
        for kind in ('ARK', 'CARTRIDGE'):
            key = 'ark_id' if kind == 'ARK' else 'set_id'
            identifiers = sorted(
                {r['ArkID'] for r in catalog['Arks']}
                if kind == 'ARK'
                else {
                    r['SetID']
                    for r in evidence()['current_sets'] + evidence()['legacy_sets']
                }
            )
            candidates = []
            for identifier in identifiers:
                r = new_record(kind, catalog)
                r[key] = fact(identifier)
                candidates.append((len(card(r, catalog)['title']), identifier))
            longest = [
                identifier for _, identifier in sorted(candidates, reverse=True)[:8]
            ]
            assert len(longest) == 8
            for i in range(80):
                number += 1
                r = new_record(kind, catalog)
                r['id'] = f'{number:08x}-0000-4000-8000-000000000001'
                r['updated_utc'] = '2026-01-01T00:00:00+00:00'
                r[key] = fact(longest[i % 8])
                r['rarity'] = fact('S')
                r['level' if kind == 'ARK' else 'enhancement_level'] = fact(
                    80 if kind == 'ARK' else 20
                )
                r = seal(r)
                validate_record(r, catalog=catalog)
                records.append(r)
        payload = json.dumps(records, ensure_ascii=False, sort_keys=True).encode(
            'utf-8'
        )
        self.fixture_hashes['LONG_NAMES_SYNTHETIC'] = hashlib.sha256(
            payload
        ).hexdigest()
        InventoryStore(self.user_data_dir, catalog, 'SYNTHETIC_2D5C').commit(
            records=records
        )

    def scenarios(self):
        yield 0.3
        inventory = self.inventory_menu
        inventory.ensure(lambda: None)
        yield from self.wait(
            lambda: inventory.store is not None and not inventory.loading,
            'Long-name inventory loaded',
            60,
        )
        for kind in ('ARK', 'CARTRIDGE'):
            inventory.show_list(kind)
            yield from self.wait(
                lambda: self.active_selector is not None and bool(self.selector_rows),
                'Long-name list',
            )
            selector = self.active_selector[2]
            assert len(selector.entries) == 80
            identifier = selector.entries[40][1]
            selector._pending_anchor = (identifier, 2)
            selector._geometry_trigger()
            yield 0.2
            self.fresh_rows(selector)
            before = selector.viewport_anchor()
            self.evidence.append(
                {
                    'phase': 'BEFORE_OPEN',
                    'kind': kind,
                    'anchor': before,
                    'height': selector.height,
                    'stride': selector.stride,
                    'scroll_y': selector.scroll_y,
                    'anchor_extent': getattr(selector, '_anchor_extent', None),
                }
            )
            widget = next(
                w for key, _, w in selector.rendered_rows() if key == identifier
            )
            x, y = widget.to_window(*widget.pos)
            sx, sy = selector.to_window(*selector.pos)
            low = max(y, sy, 0)
            high = min(y + widget.height, sy + selector.height, Window.height)
            assert high - low >= 8
            yield from self.tap(x + widget.width / 2, (low + high) / 2)
            yield from self.wait(
                lambda: (
                    self.active_debug is not None and 'Zurück' in self.active_debug[1]
                ),
                'Real item detail',
            )
            self.evidence.append(
                {
                    'phase': 'DETAIL_OPEN',
                    'kind': kind,
                    'saved_anchors': [
                        {'view': list(key), 'anchor': value}
                        for key, value in inventory.list_anchors.items()
                    ],
                }
            )
            button = self.active_debug[1]['Zurück']
            xx, yy = button.to_window(button.center_x, button.center_y)
            yield from self.tap(xx, yy)
            yield from self.wait(
                lambda: self.active_debug and 'Aktive Stücke' in self.active_debug[1],
                'Type menu after detail',
            )
            button = self.active_debug[1]['Aktive Stücke']
            xx, yy = button.to_window(button.center_x, button.center_y)
            yield from self.tap(xx, yy)
            yield from self.wait(
                lambda: self.active_selector is not None and bool(self.selector_rows),
                'Return to list',
            )
            yield 0.2
            selector = self.active_selector[2]
            after = selector.viewport_anchor()
            assert before[0] == after[0] and abs(before[1] - after[1]) <= 2, (
                kind,
                before,
                after,
            )
            self.fresh_rows(selector)
            self.capture_view(ns['out'], 'long_' + kind)
            self.active_selector[1].export_to_png(
                str(ns['out'] / ('long_' + kind + '_modal.png'))
            )
            self.evidence.append(
                {
                    'case': 'LONG_NAMES_OPEN_BACK',
                    'kind': kind,
                    'before': before,
                    'after': after,
                    'all_visible_rows_equal_fresh': True,
                }
            )
            self.active_selector[1].dismiss(animation=False)
            yield 0.1


app = Probe()
app.run()
assert app.result['status'] == 'PASS', 'See retained long-list result.json'
