"""Hosted E01 full state/geometry/texture oracle with 3 x 500 transitions."""

from pathlib import Path
from copy import deepcopy
from random import Random
from collections import Counter
import hashlib, json, os, sys

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
STEPS = int(os.environ.get('NTE_E01_STEPS', '500'))
assert STEPS in (20, 500)
if os.environ.get('GITHUB_EVENT_PATH'):
    event = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_bytes())
    if (
        (event.get('head_commit') or {})
        .get('message', '')
        .startswith('Phase 2D-5e final:')
    ):
        assert STEPS == 500, 'Final E01 must contain all 3 x 500 steps'
source = Path(__file__).with_name('console_windows.py')
raw = source.read_text(encoding='utf-8').split('\napp = Probe()')[0]
ns = {'__file__': str(source), '__name__': '_e01_full_helpers'}
exec(compile(raw, str(source), 'exec'), ns)
Base = ns['Probe']
Window = ns['ns']['Window']
ROOT = ns['ROOT']
OUT = ns['OUT']
C = ns['C']
from kivy.metrics import dp, sp, Metrics
from kivy.core.text import Label as CoreLabel
from kivy.uix.label import Label
from nte_gear_optimizer_app.inventory_row_geometry import wrapped_lines
from nte_gear_optimizer_app.inventory_cards import card_parts
from nte_gear_optimizer_app.inventory_canonical import seal
from nte_gear_optimizer_app.game_names import select_language
from nte_gear_optimizer_app.inventory_store import InventoryStore


class Probe(Base):
    extra_test_sha256 = hashlib.sha256(Path(__file__).read_bytes()).hexdigest().upper()

    def oracle(self, case):
        # The base oracle compares all rows/cards with a fresh module_rows call.
        # Avoid thousands of images: emit pictures for the named cases only.
        if case.startswith('RANDOM_'):
            capture = self.capture_view
            self.capture_view = lambda *_: None
            try:
                super().oracle(case)
            finally:
                self.capture_view = capture
        else:
            super().oracle(case)
        con = self.inventory_menu.console
        selector = con.selector
        sample = self.samples[-1]
        problems = sample['mismatches']
        rows = C.module_rows(
            con.plan,
            self.inventory_menu.store.records,
            self.inventory_menu.store.archived,
            con.shape_filter,
            con.type_filter,
        )
        _, cards = ns['uncached'](
            rows,
            self.vm.catalog,
            self.inventory_menu.store.records,
            self.inventory_menu.store.archived,
            con.plan,
            con.selected,
        )
        fonts = {
            name: CoreLabel(font_name='NTEText', font_size=sp(size), bold=bold)
            for name, size, bold in [
                ('title', 16, True),
                ('badge', 15, True),
                ('secondary', 12, False),
                ('main', 15, False),
                ('subs', 12, False),
                ('notes', 12, False),
                ('carrier', 13, False),
            ]
        }
        if not hasattr(self, 'height_reference'):
            self.height_reference = {}
            self.texture_reference = {}
        heights = {}
        for identifier, card in cards.items():
            parts = card_parts(card)
            key = (selector.width, sp(1), tuple(parts.items()), bool(card['shape']))
            if key not in self.height_reference:
                width = max(
                    dp(1),
                    selector.width - (dp(64) if card['shape'] else dp(12)) - dp(12),
                )
                badge = fonts['badge'].get_extents(parts['badge'])[0]
                height = dp(20)
                for name in ('title', 'secondary', 'main', 'subs', 'notes', 'carrier'):
                    if not parts[name]:
                        continue
                    available = max(
                        dp(1), width - (badge + dp(8) if name == 'title' else 0)
                    )
                    lines = wrapped_lines(
                        parts[name],
                        available,
                        lambda text, n=name: fonts[n].get_extents(text)[0],
                    )
                    height += lines * fonts[name].get_extents('Ag')[1] + dp(4)
                self.height_reference[key] = height
            heights[identifier] = self.height_reference[key]
        if selector._height_index.heights != heights:
            problems.append('all_card_heights')
        if (
            abs(
                selector.stride
                - (max(dp(144), max(heights.values(), default=dp(144))) + dp(4))
            )
            > 0.01
        ):
            problems.append('uniform_row_height')
        entries = list(selector.entries)
        positions = {identifier: i for i, (_, identifier) in enumerate(entries)}
        for identifier, _, widget in selector.rendered_rows():
            index = positions[identifier]
            expected_y = (
                selector.layout_manager.height - (index + 1) * selector.stride + dp(4)
            )
            if abs(widget.x) > 0.01 or abs(widget.y - expected_y) > 0.01:
                problems.append('drawn_row_position:' + identifier)
            if widget.glyph.cells != cards[identifier]['shape']:
                problems.append('drawn_glyph:' + identifier)
            rarity = cards[identifier]['rarity']
            expected_color = {
                'S': (1, 0.77, 0.31, 1),
                'A': (0.78, 0.57, 0.92, 1),
                'B': (0.38, 0.73, 1, 1),
            }.get(rarity, (1, 1, 1, 1))
            if any(
                abs(a - b) > 1e-5
                for a, b in zip(widget.parts['badge'].color, expected_color)
            ):
                problems.append('drawn_badge_color:' + identifier)
            for name, label in widget.parts.items():
                if not label.text:
                    continue
                key = (
                    label.text,
                    label.font_name,
                    label.font_size,
                    label.bold,
                    label.italic,
                    tuple(label.color),
                    tuple(label.text_size),
                    label.halign,
                    label.valign,
                    label.line_height,
                )
                if key not in self.texture_reference:
                    reference = Label(
                        text=label.text,
                        font_name=label.font_name,
                        font_size=label.font_size,
                        bold=label.bold,
                        italic=label.italic,
                        color=label.color,
                        text_size=label.text_size,
                        halign=label.halign,
                        valign=label.valign,
                        line_height=label.line_height,
                    )
                    reference.texture_update()
                    self.texture_reference[key] = (
                        reference.texture.size,
                        hashlib.sha256(reference.texture.pixels).hexdigest(),
                    )
                actual = (
                    label.texture.size,
                    hashlib.sha256(label.texture.pixels).hexdigest(),
                )
                if actual != self.texture_reference[key]:
                    problems.append('drawn_texture:' + identifier + ':' + name)
        expected_summary = C.plan_summary(
            con.plan,
            self.inventory_menu.store.records,
            self.inventory_menu.store.archived,
        )
        if con._summary != expected_summary:
            problems.append('sums_or_notices')
        expected_footer = (
            (con.notice + ' · ' if con.notice else '')
            + str(expected_summary['occupied'])
            + '/20 · Werte / Zurück'
        )
        if case.endswith('_SELECT'):
            expected_footer = C.assignment_notice(
                con.plan,
                self.inventory_menu.store.records,
                self.inventory_menu.store.archived,
                self.last_selection_request,
            ) or (con.notice + ' · Werte / Zurück')
        if case.endswith('_NO_FIT_NO_CHANGE'):
            expected_footer = self.unchanged_footer
        if con.footer.text != expected_footer:
            problems.append('drawn_footer')
            sample['expected_footer'] = expected_footer

        # Compare retained grid drawing against a newly constructed board at
        # exactly the same geometry. Ignore GPU object names, compare content.
        def signature(board, *, rendered=False):
            result = []
            for instruction in board.canvas.children:
                name = type(instruction).__name__
                if name == 'Line':
                    points = list(instruction.points)
                    closed = bool(instruction.close)
                    # Rectangle points are built lazily by Kivy's renderer.
                    # Normalize only the fresh reference. Actual observed
                    # points remain authoritative, including an empty/wrong mesh.
                    rectangle = getattr(instruction, 'rectangle', None)
                    if (
                        not rendered
                        and not points
                        and rectangle
                        and len(rectangle) == 4
                    ):
                        x, y, w, h = rectangle
                        points = [x, y, x + w, y, x + w, y + h, x, y + h]
                        closed = True
                    result.append(
                        (
                            name,
                            [
                                [round(x, 5) for x in points],
                                round(instruction.width, 5),
                                closed,
                            ],
                        )
                    )
                    continue
                fields = (
                    ('rgba',)
                    if name == 'Color'
                    else ('pos', 'size')
                    if name == 'Rectangle'
                    else ('points', 'width', 'close')
                    if name == 'Line'
                    else ()
                )
                if not fields:
                    continue
                values = []
                for field in fields:
                    value = getattr(instruction, field)
                    if isinstance(value, (tuple, list)):
                        value = [round(x, 5) for x in value]
                    elif isinstance(value, float):
                        value = round(value, 5)
                    values.append(value)
                result.append((name, values))
            return result

        fresh_board = type(con.board)(con)
        fresh_board.pos, fresh_board.size = con.board.pos, con.board.size
        fresh_board.redraw()
        grid = signature(con.board, rendered=True)
        fresh_grid = signature(fresh_board)
        if grid != fresh_grid:
            problems.append('retained_grid_drawings')
            count = getattr(self, 'grid_diagnostics', 0)
            if count < 3:
                self.grid_diagnostics = count + 1
                (OUT / f'GRID_MISMATCH_{count + 1:02}.json').write_text(
                    json.dumps(
                        {
                            'case': case,
                            'actual': grid,
                            'fresh': fresh_grid,
                            'pos': list(con.board.pos),
                            'size': list(con.board.size),
                            'selected': con.selected,
                        },
                        indent=2,
                    )
                    + '\n',
                    encoding='utf-8',
                    newline='\n',
                )
        sample['grid_draw_sha256'] = hashlib.sha256(
            json.dumps(grid).encode()
        ).hexdigest()
        if not 0 <= selector.scroll_y <= 1:
            problems.append('scroll_position_range')
        sample['height_map_sha256'] = hashlib.sha256(
            json.dumps(heights, sort_keys=True).encode()
        ).hexdigest()
        sample['font_readback'] = Metrics.fontscale
        if case.startswith('RANDOM_'):
            sample['drawn_count'] = len(sample.pop('drawn'))

    def settle(self):
        yield 0.03

    def extra_scenarios(self):
        con = self.inventory_menu.console
        store = self.inventory_menu.store
        assert Metrics.fontscale == 1
        # Case 5: actual cancellation preserves the placed plan.
        yield from self.place_one()
        previous = deepcopy(con.plan)
        self.click(con.plan_button)
        yield 0.2
        yield from self.action('Alles leeren')
        yield from self.action('Abbrechen')
        assert con.plan == previous
        self.oracle('CANCEL_CLEAR')
        # Case 6: actual handlers, earlier ID/content return and delete another.
        old = deepcopy(con.plan)
        con.create_plan()
        yield from self.settle()
        self.oracle('NEW_PLAN')
        con.copy_plan()
        yield from self.settle()
        self.oracle('COPY_PLAN')
        copied_id = con.plan['id']
        yield from self.wait(
            lambda: all(f.done() for f in self.persistence.futures), 'Copied plan saved'
        )
        con.confirm_delete()
        yield 0.2
        yield from self.action('Löschen bestätigen')
        yield from self.wait(
            lambda: (
                con.plan['id'] != copied_id
                and all(p['id'] != copied_id for p in con.store.plans)
            ),
            'Copied plan deleted',
        )
        self.oracle('DELETE_OTHER_PLAN')
        con.plan = deepcopy(old)
        con.show()
        yield from self.settle()
        self.oracle('RETURN_EARLIER_PLAN')
        # Case 7: filters, language, mask and character return paths.
        for name, value in [
            ('shape_filter', con.shape(store.records[0])),
            ('type_filter', 'II'),
        ]:
            con.set_filter(name, value)
            yield from self.settle()
            self.oracle(name + '_ON')
            con.set_filter(name, None)
            yield from self.settle()
            self.oracle(name + '_BACK')
        for language in ('en', 'de'):
            select_language(language)
            con.show()
            yield from self.settle()
            self.oracle('LANGUAGE_' + language)
        original = deepcopy(con.plan)
        con.plan['mask_id'] = next(
            k for k in C.geometry()['masks'] if k != original['mask_id']
        )
        con.show()
        yield from self.settle()
        self.oracle('MASK_CHANGED')
        con.plan = deepcopy(original)
        con.show()
        yield from self.settle()
        self.oracle('MASK_BACK')
        for character in ('ADLER', 'AKANE'):
            selector = self.inventory_menu.select
            try:
                self.inventory_menu.select = lambda title, entries, chosen, **kw: (
                    chosen(character)
                )
                con.choose_character()
            finally:
                self.inventory_menu.select = selector
            yield from self.settle()
            self.oracle('CHARACTER_' + character)
        # Case 8: archived, edited, then freshly loaded inventory objects.
        target = next(r for r in store.records if r['record_type'] == 'MODULE')
        store.archive(target['id'])
        con.show()
        yield from self.settle()
        self.oracle('ARCHIVED')
        store.restore(target['id'])
        con.show()
        yield from self.settle()
        self.oracle('RESTORED')
        changed = deepcopy(target)
        node = changed['main_stats']['STAT_ATK']['value']
        node['value'] = str(int(node['value']) + 1)
        store.put(seal(changed), edited=True)
        con.show()
        yield from self.settle()
        self.oracle('VALUES_EDITED')
        self.inventory_menu.store = InventoryStore(
            self.user_data_dir, self.vm.catalog, 'SYNTHETIC'
        ).load()
        store = self.inventory_menu.store
        con.show()
        yield from self.settle()
        self.oracle('INVENTORY_RELOADED')
        # Case 9: actual clear click with a native store-write exception.
        yield from self.wait(
            lambda: all(f.done() for f in self.persistence.futures),
            'Earlier fixture writes finished',
        )
        original_put = con.store.put

        def fail(*_args, **_kwargs):
            raise OSError('Synthetic plan write failure')

        con.store.put = fail
        try:
            yield from self.clear()
            yield from self.wait(
                lambda: 'nicht gesichert' in con.notice,
                'Visible native plan save failure',
            )
            self.oracle('SAVE_FAILED_CLEAR')
        finally:
            con.store.put = original_put
        # Three mixed fixed sequences. Direct handlers exercise the UI/cache;
        # real pointer-only cases 1-3 are already run by the base scenario.
        self.random_coverage = {}
        (OUT / 'TEST_SCOPE.json').write_text(
            json.dumps({'steps_per_seed': STEPS, 'seeds': 3, 'complete': STEPS == 500})
            + '\n',
            encoding='utf-8',
            newline='\n',
        )
        for seed in (205501, 205502, 205503):
            rng = Random(seed)
            con.plan = C.new_plan('AKANE')
            con.selected = None
            con.shape_filter = con.type_filter = None
            con.notice = ''
            con.show()
            yield from self.settle()
            earlier = [deepcopy(con.plan)]
            coverage = Counter()
            for step in range(STEPS):
                choice = rng.randrange(21)
                if step % 50 in (0, 1, 2, 3):
                    choice = step % 50
                if step % 10 == 9:
                    popup = self.inventory_menu.settings.popup
                    try:
                        # Invoke the actual confirmation callback; preserve the
                        # product's selection/save/notice semantics exactly.
                        self.inventory_menu.settings.popup = lambda title, actions: (
                            dict(actions)['Leeren bestätigen']()
                        )
                        con.confirm_clear()
                    finally:
                        self.inventory_menu.settings.popup = popup
                    action = 'CLEAR'
                elif choice in (0, 1) and step % 50 in (0, 1):
                    if step % 50 == 0:
                        con.shape_filter = con.type_filter = None
                        con.show()
                        yield from self.settle()
                    yield from self.place_one(drag=choice == 1)
                    action = 'PHYSICAL_DRAG' if choice else 'PHYSICAL_TAP'
                elif choice in (0, 1):
                    possible = [
                        r
                        for r in C.module_rows(con.plan, store.records, store.archived)
                        if r['fits'] and not C.placement(con.plan, r['record']['id'])
                    ]
                    if possible:
                        row = rng.choice(possible)
                        identifier = row['record']['id']
                        place = rng.choice(
                            C.possible_places(con.plan, identifier, row['shape_id'])
                        )
                        con.drop(identifier, *place)
                        action = 'PLACE_HANDLER'
                    else:
                        self.unchanged_footer = con.footer.text
                        action = 'NO_FIT_NO_CHANGE'
                elif choice == 2 and con.plan['placements']:
                    con.remove(rng.choice(con.plan['placements'])['item_id'])
                    action = 'REMOVE'
                elif choice == 3:
                    self.last_selection_request = rng.choice(
                        [
                            r
                            for r in store.records
                            if r['record_type'] == 'MODULE'
                            and r['id'] not in store.archived
                        ]
                    )['id']
                    con.select_piece(self.last_selection_request)
                    action = 'SELECT'
                elif choice == 4:
                    con.plan = deepcopy(con.plan)
                    con._placement_changed = False
                    con.show()
                    action = 'EARLIER_OBJECT_RETURN'
                elif choice == 5:
                    con.set_filter('type_filter', rng.choice([None, 'II', 'III', 'IV']))
                    action = 'FILTER'
                elif choice == 6:
                    select_language(rng.choice(['de', 'en']))
                    con.show()
                    action = 'LANGUAGE'
                elif choice == 7:
                    con.plan['mask_id'] = rng.choice(list(C.geometry()['masks']))
                    con._placement_changed = False
                    con.show()
                    action = 'MASK'
                elif choice == 9:
                    module = rng.choice(
                        [r for r in store.records if r['record_type'] == 'MODULE']
                    )
                    if module['id'] in store.archived:
                        store.restore(module['id'])
                    else:
                        store.archive(module['id'])
                    con.show()
                    action = 'ARCHIVE_RESTORE'
                elif choice == 10:
                    module = deepcopy(
                        rng.choice(
                            [r for r in store.records if r['record_type'] == 'MODULE']
                        )
                    )
                    node = module['main_stats']['STAT_ATK']['value']
                    node['value'] = str(int(node['value']) + 1)
                    store.put(seal(module), edited=True)
                    con.show()
                    action = 'EDIT'
                elif choice == 11:
                    store = InventoryStore(
                        self.user_data_dir, self.vm.catalog, 'SYNTHETIC'
                    ).load()
                    self.inventory_menu.store = store
                    con.show()
                    action = 'RELOAD'
                elif choice in (12, 13):
                    earlier.append(deepcopy(con.plan))
                    (con.create_plan if choice == 12 else con.copy_plan)()
                    action = 'NEW_PLAN' if choice == 12 else 'COPY_PLAN'
                elif choice == 14:
                    con.plan = deepcopy(rng.choice(earlier))
                    con.selected = None
                    con._placement_changed = False
                    con.show()
                    action = 'RETURN_EARLIER_PLAN'
                elif choice == 15:
                    yield from self.wait(
                        lambda: all(f.done() for f in self.persistence.futures),
                        'Before delete',
                    )
                    old_id = con.plan['id']
                    con.confirm_delete()
                    yield 0.05
                    yield from self.action('Löschen bestätigen')
                    yield from self.wait(
                        lambda: (
                            con.plan['id'] != old_id
                            and all(p['id'] != old_id for p in con.store.plans)
                        ),
                        'Random delete completed',
                    )
                    action = 'DELETE_PLAN'
                elif choice == 16:
                    before = deepcopy(con.plan)
                    con.confirm_clear()
                    yield 0.05
                    yield from self.action('Abbrechen')
                    assert con.plan == before
                    action = 'CANCEL_CLEAR'
                elif choice == 17:
                    yield from self.wait(
                        lambda: all(f.done() for f in self.persistence.futures),
                        'Before failed save',
                    )
                    original_put = con.store.put
                    con.notice = ''
                    con.store.put = fail
                    try:
                        con.save()
                        yield from self.wait(
                            lambda: 'nicht gesichert' in con.notice,
                            'Random save failure shown',
                        )
                        con.show()
                    finally:
                        con.store.put = original_put
                    action = 'SAVE_FAILURE'
                elif choice == 18:
                    Window.size = (rng.choice([320, 411, 500]), 860)
                    con.show()
                    yield 0.15
                    action = 'RESIZE'
                elif choice == 19:
                    con.set_filter(
                        'shape_filter',
                        rng.choice([None] + list(C.geometry()['shapes'])),
                    )
                    action = 'SHAPE_FILTER'
                elif choice == 20:
                    character = rng.choice(['AKANE', 'ADLER', None])
                    selector = self.inventory_menu.select
                    try:
                        self.inventory_menu.select = (
                            lambda title, entries, chosen, **kw: chosen(character)
                        )
                        con.choose_character()
                    finally:
                        self.inventory_menu.select = selector
                    action = 'CHARACTER'
                else:
                    con._placement_changed = False
                    con.refresh()
                    con.selector.scroll_y = rng.random()
                    action = 'REFRESH_SCROLL'
                coverage[action] += 1
                yield from self.settle()
                self.oracle(f'RANDOM_{seed}_{step}_{action}')
                if step % 100 == 99:
                    (OUT / 'PROGRESS.json').write_text(
                        json.dumps(
                            {
                                'seed': seed,
                                'step': step,
                                'checks': len(self.samples),
                                'failures': sum(
                                    bool(s['mismatches']) for s in self.samples
                                ),
                            }
                        )
                        + '\n',
                        encoding='utf-8',
                        newline='\n',
                    )

            required = {
                'CLEAR',
                'PHYSICAL_TAP',
                'PHYSICAL_DRAG',
                'ARCHIVE_RESTORE',
                'EDIT',
                'RELOAD',
                'NEW_PLAN',
                'COPY_PLAN',
                'RETURN_EARLIER_PLAN',
                'DELETE_PLAN',
                'CANCEL_CLEAR',
                'SAVE_FAILURE',
                'RESIZE',
                'SHAPE_FILTER',
                'CHARACTER',
                'REMOVE',
                'SELECT',
                'FILTER',
                'LANGUAGE',
                'MASK',
            }
            if STEPS == 500:
                assert required <= coverage.keys(), (seed, required - coverage.keys())
            self.random_coverage[str(seed)] = dict(coverage)
            (OUT / 'RANDOM_COVERAGE.json').write_text(
                json.dumps(self.random_coverage, indent=2) + '\n',
                encoding='utf-8',
                newline='\n',
            )


app = Probe()
app.run()
assert app.result['status'] == 'PASS', app.result
