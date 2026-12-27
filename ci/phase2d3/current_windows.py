"""Hosted CI desktop only: actual guide cards, large importer and refresh timing."""

import os, sys, time, json
from pathlib import Path

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
root = Path.cwd()
sys.argv = [str(root / 'ci/phase2d2/current_windows.py'), '412x860', '1']
source = root / 'ci/phase2d2/current_windows.py'
prefix = (
    source.read_text(encoding='utf-8')
    .split('\napp = Probe()')[0]
    .replace('build/d2_current_windows', 'build/d3_current_windows')
)
ns = {'__file__': str(source), '__name__': '_d3_current_windows'}
exec(compile(prefix, str(source), 'exec'), ns)
Base = ns['Probe']
out = ns['out']
from nte_gear_optimizer_app import console_plans as C
from nte_gear_optimizer_app.console_transfer import encode
from nte_gear_optimizer_app.inventory_canonical import seal
from copy import deepcopy
import uuid


class Probe(Base):
    def scenarios(self):
        yield 0.5
        for character in ['AKANE', 'ZERO', 'NITSA']:
            self.vm.choose_character(character)
            self.vm.choose_profile(self.vm.profiles()[0]['BuildProfileID'])
            for key, value in {
                'ProfileType': 'DAMAGE',
                'ScalingStat': 'ANG',
                'CritEligible': 'FALSE',
                'BreakEligible': 'FALSE',
                'CycleType': 'NONE',
            }.items():
                self.vm.set_override(key, value)
            for group in self.vm.groups():
                self.vm.zero_group(group)
            for group in self.vm.groups(parts=True):
                self.vm.zero_group(group, parts=True)
            self.vm.current['ScaleDirect'] = '1000'
            self.vm.item_y['ScaleDirect'] = '10'
            self.vm.step = 3
            self.vm.calculate()
            self.render()
            yield 0.7
            card = self.active_page['controls'][('card', 'guide')]
            self.scroll.scroll_to(card, padding=10, animate=False)
            yield 0.3
            self.capture_view(out, 'guide_' + character)
            card.export_to_png(str(out / ('guide_card_' + character + '.png')))
            assert 'STAT_' not in self.vm.compact_display()
        self.click(self.settings_button)
        yield 0.2
        yield from self.action('Inventar')
        yield from self.wait(
            lambda: self.inventory_menu.store is not None, 'Inventory loaded'
        )
        # Synthetic provenance-only fixture for the required single count notice.
        from nte_gear_optimizer_app.comparison_storage import data_stamp

        old_catalog = json.loads(
            (root / 'data/patch_1_6_r1/base_catalog_2d2.json').read_bytes()
        )
        rows = deepcopy(self.inventory_menu.store.records)
        for row in rows[:700]:
            row['data_stamp'] = data_stamp(old_catalog)
            row.update(seal(row))
        self.inventory_menu.store.commit(records=rows)
        assert self.inventory_menu.store.different_stamp_count() == 700
        # Reopen through the existing modal boundary, not a second stacked dialog.
        self.active_debug[0].dismiss(animation=False)
        self.active_debug = None
        self.inventory_menu._menu()
        yield 0.3
        modal = self.active_debug[0]
        from kivy.uix.label import Label

        title_texts = [w.text for w in modal.walk() if isinstance(w, Label)]
        assert any('700 Stücke mit anderem Datenstand' in t for t in title_texts)
        self.capture_view(out, 'inventory_menu')
        # A tall CI window exceeds the hosted desktop: this actual modal canvas
        # is authoritative for the offscreen title, unlike the OS capture.
        modal.export_to_png(str(out / 'modal_inventory_menu.png'))
        self.evidence.append(
            {
                'case': 'inventory_single_stamp_count',
                'count': 700,
                'title_texts': title_texts,
                'authoritative_image': 'modal_inventory_menu.png',
            }
        )
        yield from self.action('Konsole planen')
        c = self.inventory_menu.console
        yield from self.wait(
            lambda: c.popup is not None and c.selector.rows, 'Console loaded'
        )
        extra = []
        for i in range(24):
            record = deepcopy(self.inventory_menu.store.records[i])
            record['id'] = str(uuid.uuid4())
            extra.append(seal(record))
        self.inventory_menu.store.commit(
            records=self.inventory_menu.store.records + extra
        )
        samples = []
        for _ in range(22):
            start = time.perf_counter()
            c.refresh()
            elapsed = (time.perf_counter() - start) * 1000
            samples.append(elapsed)
            yield 0.05
        self.evidence.append(
            {
                'case': 'console_refresh_2024',
                'records': 2024,
                'samples_ms': samples[2:],
                'scope': 'Python refresh and widget update on hosted CI, not Samsung presentation',
            }
        )
        self.capture_view(out, 'console_2024')
        plans = [
            dict(
                C.new_plan('AKANE', 'PRIVATE_SYNTHETIC_' + str(i)),
                id='synthetic-' + str(i),
            )
            for i in range(999)
        ]
        plans.insert(0, deepcopy(c.store.plans[0]))
        start = time.perf_counter()
        c.import_payload(encode(plans))
        yield from self.wait(
            lambda: (
                self.active_selector is not None
                and len(getattr(self.active_selector[2], 'entries', ())) == 1000
                and bool(self.active_selector[2].rendered_rows())
            ),
            'Thousand plan result',
            seconds=120,
        )
        elapsed = (time.perf_counter() - start) * 1000
        selector = self.active_selector[2]
        assert len(selector.entries) == 1000
        assert len(selector.rendered_rows()) < 30
        self.capture_view(out, 'plans_1000_import_result')
        self.evidence.append(
            {
                'case': 'plans_1000_import_result',
                'rows': 1000,
                'pooled_widgets': len(selector.rendered_rows()),
                'duration_ms': elapsed,
            }
        )
        report = self.debug.journal.report(
            self.debug.device(), self.debug.state(), full=True
        )
        assert 'PRIVATE_SYNTHETIC_' not in report
        (out / 'PRIVATE_REPORT_AUDIT.txt').write_text(
            report, encoding='utf-8', newline='\n'
        )


app = Probe()
app.run()
assert app.result['status'] == 'PASS', app.result
