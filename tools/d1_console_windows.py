"""Isolated CI OS-pointer tests. Never run on the user's computer."""

import os, sys, json, time, traceback
from pathlib import Path

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
root = Path(__file__).resolve().parents[1]
if len(sys.argv) == 1:
    import subprocess

    results = []
    sizes = ['320x640', '375x667', '390x844', '412x860', '430x932']
    for size in sizes:
        for font in ['1', '1.3']:
            env = dict(
                os.environ, KIVY_METRICS_DENSITY='1', KIVY_METRICS_FONTSCALE=font
            )
            results.append(
                subprocess.run(
                    [sys.executable, __file__, size, font], env=env, timeout=360
                ).returncode
            )
    assert results == [0] * (len(sizes) * 2), results
    raise SystemExit(0)
size, font = sys.argv[1:]
os.environ.update(KIVY_METRICS_DENSITY='1', KIVY_METRICS_FONTSCALE=font)
width, height = map(int, size.split('x'))
base = root / 'build/d1_console_windows'
base.mkdir(parents=True, exist_ok=True)
out = base / (size + '_' + font)
assert not out.exists()
out.mkdir()
metadata = root / 'BUILD_METADATA.json'
if not metadata.exists():
    metadata.write_text(
        json.dumps(
            {
                'test_build': True,
                'commit': os.environ['GITHUB_SHA'],
                'app_version': '0.29.0 Phase 2D-3 (CI)',
            }
        )
        + '\n',
        encoding='utf-8',
        newline='\n',
    )
source = root / 'tools/a3_desktop_fields.py'
prefix = source.read_text(encoding='utf-8').split('\napp = FieldProbe()')[0]
prefix = prefix.replace(
    "Config.set('graphics', 'width', '900')",
    f"Config.set('graphics', 'width', '{width}')",
)
prefix = prefix.replace(
    "Config.set('graphics', 'height', '700' if sys.platform == 'win32' else '850')",
    f"Config.set('graphics', 'height', '{height}')",
)
prefix = prefix.replace(
    'out = Path(sys.argv[1])\nout.mkdir(parents=True, exist_ok=False)',
    'out = Path(' + repr(str(out)) + ')',
)
ns = {'__file__': str(source), '__name__': '_d1_ci_native_helpers'}
exec(compile(prefix, str(source), 'exec'), ns)
Base, Clock, Window, native = (
    ns['FieldProbe'],
    ns['Clock'],
    ns['Window'],
    ns['native_button'],
)
from d1_prepare_fixture import prepare
from nte_gear_optimizer_app import console_plans as C
from types import SimpleNamespace


def pointer(x, y, pressed=None):
    target = SimpleNamespace(center_x=x, center_y=y, to_window=lambda x, y: (x, y))
    native(target, pressed)


class ConsoleProbe(Base):
    @property
    def user_data_dir(self):
        return str(out / 'app_data')

    def build(self):
        prepare(out / 'app_data')
        from kivy.metrics import Metrics

        assert abs(Metrics.fontscale - float(font)) < 1e-6
        (out / 'FONT_PROCESS.json').write_text(
            json.dumps({'requested': float(font), 'readback': Metrics.fontscale})
            + '\n',
            encoding='utf-8',
            newline='\n',
        )
        return super().build()

    def capture_view(self, out, name):
        from kivy.metrics import Metrics

        assert abs(Metrics.fontscale - float(font)) < 1e-6
        (out / ('font_readback_' + name + '.json')).write_text(
            json.dumps({'requested': float(font), 'readback': Metrics.fontscale})
            + '\n',
            encoding='utf-8',
            newline='\n',
        )
        super().capture_view(out, name)
        console = getattr(getattr(self, 'inventory_menu', None), 'console', None)
        if console is not None and console.popup is not None:
            # Add the actual modal widget canvas, not root_box (which excludes
            # ModalView). Keep the original OS capture too. Hosted tall windows
            # can extend beyond the desktop and leave stale OS-capture regions.
            # Capture only outside measured gestures; never synthesize UI.
            console.popup.export_to_png(str(out / ('modal_' + name + '.png')))

    def wait(self, predicate, message, seconds=20):
        deadline = time.monotonic() + seconds
        while not predicate():
            assert time.monotonic() < deadline, message
            yield 0.03

    def action(self, prefix):
        yield from self.wait(
            lambda: (
                self.active_debug
                and sum(name.startswith(prefix) for name in self.active_debug[1]) == 1
            ),
            'expected dialog action missing: ' + prefix,
        )
        matches = [
            b for name, b in self.active_debug[1].items() if name.startswith(prefix)
        ]
        assert len(matches) == 1, (prefix, list(self.active_debug[1]))
        button = matches[0]
        if self.active_debug_scroll:
            self.active_debug_scroll.scroll_to(button, padding=10, animate=False)
        yield 0.2
        self.click(button)
        yield 0.25
        yield from self.wait_click(lambda: True, 'console action ' + prefix)
        yield 0.05

    def click(self, widget):
        # Same proven hosted-monitor accommodation as c3b_buttons_windows.py.
        # Keep the requested full logical mobile size and actual OS events.
        x, y = widget.to_window(widget.center_x, widget.center_y)
        Window.left = round(450 - x)
        Window.top = round(400 - (Window.height - y))
        Clock.schedule_once(lambda _: super(ConsoleProbe, self).click(widget), 0.2)

    def position_gesture(self, start, target):
        import ctypes

        screen_w = ctypes.windll.user32.GetSystemMetrics(0)
        screen_h = ctypes.windll.user32.GetSystemMetrics(1)
        assert abs(start[1] - target[1]) + 100 < screen_h, (
            'CI monitor cannot contain complete gesture'
        )
        Window.left = round(screen_w / 2 - (start[0] + target[0]) / 2)
        Window.top = round(screen_h / 2 - (Window.height - (start[1] + target[1]) / 2))
        self.evidence.append(
            {
                'ci_desktop': [screen_w, screen_h],
                'logical_window': list(Window.size),
                'gesture_window_position': [Window.left, Window.top],
            }
        )
        yield 0.2

    def tap_point(self, x, y):
        yield from self.position_gesture((x, y), (x, y))
        pointer(x, y)
        yield 0.08
        pointer(x, y, True)
        yield 0.08
        pointer(x, y, False)
        yield 0.15

    def cell(self, row, col):
        board = self.inventory_menu.console.board
        x, y = board.to_window(*board.pos)
        unit = board.width / 5
        return x + (col - 0.5) * unit, y + (5.5 - row) * unit

    def drag(self, start, target, *, invalid=False, visual=False):
        yield from self.position_gesture(start, target)
        pointer(*start)
        yield 0.1
        pointer(*start, True)
        yield 0.45
        for i in range(1, 13):
            x = start[0] + (target[0] - start[0]) * i / 12
            y = start[1] + (target[1] - start[1]) * i / 12
            pointer(x, y)
            yield 0.025
        if visual:
            self.capture_view(out, 'drag')
        pointer(*target, False)
        yield 0.2

    def scenarios(self):
        yield 0.5
        self.click(self.settings_button)
        yield 0.2
        yield from self.action('Inventar')
        yield from self.wait(
            lambda: self.inventory_menu.store is not None, 'inventory load', 60
        )
        yield from self.action('Konsole planen')
        console = self.inventory_menu.console
        yield from self.wait(
            lambda: console.popup is not None and console.selector.rows,
            'console not visible',
        )
        assert len(self.inventory_menu.store.records) == 2000
        assert console.board.width / 5 >= 48
        if width == 412:
            assert console.board.width / 5 >= 60
        assert console.selector.height >= 48
        for number in range(1, 5):
            self.click(console.config_button)
            yield 0.2
            yield from self.action('Typ ' + str(number))
            yield from self.wait(
                lambda: (
                    console.popup is not None
                    and console.plan['mask_id'].endswith(str(number))
                ),
                'mask selection',
            )
            self.capture_view(out, 'type_' + str(number))
            yield 0.1
        self.click(console.config_button)
        yield 0.2
        yield from self.action('Typ 2')
        yield 0.2
        # Synthetic preparation only; selection and placement below use OS pointers.
        review_cases = []
        for shape, mask, desired in [
            ('SHAPE_CORNER_4', 'CONSOLE_MASK_TYPE_2', (2, 3)),
            ('SHAPE_ZIGZAG_1', 'CONSOLE_MASK_TYPE_1', (1, 3)),
            ('SHAPE_ZIGZAG_2', 'CONSOLE_MASK_TYPE_2', (2, 2)),
            ('SHAPE_HORIZONTAL_2', 'CONSOLE_MASK_TYPE_2', (2, 3)),
        ]:
            if (
                os.environ.get('NTE_D1B_BASELINE_CASE')
                and os.environ['NTE_D1B_BASELINE_CASE'] != shape
            ):
                continue
            console.plan['placements'] = []
            console.plan['mask_id'] = mask
            if shape == 'SHAPE_CORNER_4':
                other = next(
                    r
                    for r in self.inventory_menu.store.records
                    if console.shape(r) == 'SHAPE_HORIZONTAL_2'
                )
                assert C.set_piece(console.plan, other, 2, 2) is None
            console.set_filter('shape_filter', shape)
            yield from self.wait(lambda: console.selector.rows, 'Review shape rows')
            row = next(
                r
                for r in console.selector.rendered_rows()
                if console.row_by_id[r[0]]['shape_id'] == shape
            )
            identifier_review = row[0]
            if shape == 'SHAPE_HORIZONTAL_2':
                assert (
                    C.set_piece(console.plan, console.record(identifier_review), 2, 2)
                    is None
                )
                console.refresh()
                yield 0.1
                yield from self.wait(
                    lambda: any(
                        entry[0] == identifier_review
                        for entry in console.selector.rendered_rows()
                    ),
                    'Refreshed review row attached',
                )
                row = next(
                    entry
                    for entry in console.selector.rendered_rows()
                    if entry[0] == identifier_review
                )
            self.click(row[2])
            yield from self.wait(
                lambda: console.selected == identifier_review, 'Review selected'
            )
            touched = min(C.occupied(shape, *desired))
            assert (
                C.candidate_issue(console.plan, identifier_review, shape, *desired)
                is None
            )
            yield from self.tap_point(*self.cell(*touched))
            actual = C.placement(console.plan, identifier_review)
            assert (
                actual is not None and (actual['row'], actual['column']) == desired
            ), ('H01_NATIVE_CASE', shape, actual, desired)
            # Rejected cells retain selection and never open the neighbor menu.
            rejected_cells = [(min(C.all_cells() - C.usable(mask)), 'Feld gesperrt')]
            if shape == 'SHAPE_CORNER_4':
                rejected_cells.append(((2, 2), 'Feld belegt'))
            for rejected_cell, message in rejected_cells:
                first_occupied = min(C.occupied(shape, *desired))
                yield from self.tap_point(*self.cell(*first_occupied))
                yield from self.action('Verschieben')
                before_rejected = json.dumps(console.plan, sort_keys=True)
                yield from self.tap_point(*self.cell(*rejected_cell))
                assert console.selected == identifier_review
                assert console.notice == message
                assert self.active_debug[0] is console.popup
                assert json.dumps(console.plan, sort_keys=True) == before_rejected
                assert console.back() is True
            self.capture_view(out, 'review_' + shape)
            review_cases.append(
                {
                    'shape': shape,
                    'tap': list(touched),
                    'anchor': list(desired),
                    'status': 'PASS',
                }
            )
            # Existing shape grab point remains fixed: one cell right, then back.
            for dr, dc in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
                before = (actual['row'], actual['column'])
                target_anchor = (before[0] + dr, before[1] + dc)
                if (
                    C.candidate_issue(
                        console.plan, identifier_review, shape, *target_anchor
                    )
                    is not None
                ):
                    continue
                # Select through the real piece menu before dragging: Down must
                # not place early, and the original grab point must survive.
                grabbed = min(C.occupied(shape, *before))
                yield from self.tap_point(*self.cell(*grabbed))
                yield from self.action('Verschieben')
                yield from self.wait(
                    lambda: console.selected == identifier_review, 'Selected grid drag'
                )
                destination = (grabbed[0] + dr, grabbed[1] + dc)
                yield from self.drag(self.cell(*grabbed), self.cell(*destination))
                actual = C.placement(console.plan, identifier_review)
                assert (actual['row'], actual['column']) == target_anchor
            # Overlapping movement by a real selected tap uses this shape's field.
            console.select_piece(identifier_review)
            before = (actual['row'], actual['column'])
            touched = min(C.occupied(shape, *before))
            yield from self.tap_point(*self.cell(*touched))
            actual = C.placement(console.plan, identifier_review)
            assert (actual['row'], actual['column']) == before
        self.evidence.append({'review_native_cases': review_cases})
        console.plan['placements'] = []
        console.plan['mask_id'] = 'CONSOLE_MASK_TYPE_2'
        console.set_filter('shape_filter', None)
        yield from self.wait(
            lambda: console.selector.rows, 'Restore original regression'
        )
        # Stationary holds on first/last visible rows must never place a piece.
        # Pool rows live in layout-manager coordinates; intersect in Window space.
        sx, sy = console.selector.to_window(*console.selector.pos)
        visible_hold_rows = []
        for entry in console.selector.rendered_rows():
            widget = entry[2]
            rx, ry = widget.to_window(*widget.pos)
            low = max(ry, sy)
            high = min(ry + widget.height, sy + console.selector.height)
            if high > low:
                visible_hold_rows.append(
                    (entry, (rx + widget.width / 2, (low + high) / 2))
                )
        assert visible_hold_rows
        for held_row, (hx, hy) in [visible_hold_rows[0], visible_hold_rows[-1]]:
            before_hold = json.dumps(console.plan, sort_keys=True)
            yield from self.position_gesture((hx, hy), (hx, hy))
            pointer(hx, hy, True)
            yield 0.6
            pointer(hx, hy, False)
            yield 0.2
            assert json.dumps(console.plan, sort_keys=True) == before_hold
            assert console.selected == held_row[0]
        self.evidence.append({'stationary_holds_first_last': 'PASS'})
        # A diagonal one-field snap beyond a blocked top/right corner.
        console.selected = None
        snap_record = next(
            rec
            for rec in self.inventory_menu.store.records
            if console.shape(rec) == 'SHAPE_VERTICAL_2'
        )
        assert C.set_piece(console.plan, snap_record, 3, 2) is None
        console.refresh()
        yield 0.1
        yield from self.drag(self.cell(3, 2), self.cell(1, 6))
        snapped = C.placement(console.plan, snap_record['id'])
        assert (snapped['row'], snapped['column']) == (2, 5)
        self.evidence.append({'diagonal_one_cell_snap': 'PASS'})
        console.plan['placements'] = []
        console.refresh()
        yield 0.1
        first = next(
            row
            for row in console.selector.rendered_rows()
            if console.row_by_id[row[0]]['shape_id'] == 'SHAPE_HORIZONTAL_2'
        )
        identifier = first[0]
        self.click(first[2])
        yield from self.wait(
            lambda: console.selected == identifier, 'tap module selects'
        )
        yield from self.tap_point(*self.cell(2, 1))
        assert C.placement(console.plan, identifier)['row'] == 2
        self.evidence.append({'tap_placement': 'PASS'})
        # A real held OS pointer moves an existing placed module.
        start = self.cell(2, 1)
        x, y = self.cell(4, 3)
        unit = console.board.width / 5
        # Existing grid piece preserves its grab point; only list drag is offset.
        target = (x, y)
        yield from self.drag(start, target)
        assert (
            C.placement(console.plan, identifier)['row'],
            C.placement(console.plan, identifier)['column'],
        ) == (4, 3)
        self.evidence.append({'drag_existing': 'PASS'})
        (out / 'drag_profile.json').write_text(
            json.dumps(console.last_drag_profile, indent=2),
            encoding='utf-8',
            newline='\n',
        )
        # A stationary grid press correctly opens the piece menu. For a drag
        # screenshot, actually move the piece, then restore its asserted place.
        yield from self.drag(self.cell(4, 3), self.cell(3, 3), visual=True)
        assert C.placement(console.plan, identifier)['row'] == 3
        yield from self.drag(self.cell(3, 3), self.cell(4, 3))
        assert C.placement(console.plan, identifier)['row'] == 4
        # Real list hold, distinct module; reject an out-of-board drop without loss.
        import ctypes

        scroll = console.selector
        x, y = scroll.to_window(scroll.center_x, scroll.center_y)
        yield from self.position_gesture((x, y), (x, y))
        pointer(x, y)
        yield 0.08
        ctypes.windll.user32.mouse_event(0x0800, 0, 0, -120, 0)
        yield 0.3

        def visible_rows():
            xx, yy = scroll.to_window(*scroll.pos)
            result = []
            for entry in scroll.rendered_rows():
                widget = entry[2]
                rx, ry = widget.to_window(*widget.pos)
                low, high = max(ry, yy), min(ry + widget.height, yy + scroll.height)
                if (
                    entry[0] != identifier
                    and high - low >= min(widget.height, scroll.height) * 0.4
                ):
                    result.append(
                        (
                            entry,
                            (max(rx, xx) + min(rx + widget.width, xx + scroll.width))
                            / 2,
                            (low + high) / 2,
                        )
                    )
            return result

        for _ in range(12):
            candidates = visible_rows()
            if candidates:
                break
            yield from self.position_gesture((x, y), (x, y))
            pointer(x, y)
            ctypes.windll.user32.mouse_event(0x0800, 0, 0, -120, 0)
            yield 0.2
        assert candidates, 'No visible distinct list module after native scroll'
        second, sx, sy = candidates[0]
        self.evidence.append(
            {
                'distinct_list_drag_start': {
                    'id': second[0],
                    'point': [sx, sy],
                    'viewport': list(scroll.pos) + list(scroll.size),
                }
            }
        )
        before = json.dumps(console.plan, sort_keys=True)
        yield from self.drag(
            (sx, sy),
            (console.board.right + 3 * unit, console.board.center_y),
            invalid=True,
        )
        assert json.dumps(console.plan, sort_keys=True) == before
        assert console.notice in ('außerhalb', 'Feld gesperrt')
        self.capture_view(out, 'rejected')
        self.evidence.append({'rejected_drop_preserves_plan': 'PASS'})
        # A distinct list-held module must also be placeable, not just rejected.
        matches = [
            (entry, px, py) for entry, px, py in visible_rows() if entry[0] == second[0]
        ]
        assert len(matches) == 1, (
            'Same distinct module must remain visible after rejection'
        )
        second, sx, sy = matches[0]
        x, y = self.cell(2, 1)
        yield from self.drag((sx, sy), (x, y - unit / 2 - 48))
        assert C.placement(console.plan, second[0]) is not None
        assert len(console.plan['placements']) == 2
        self.evidence.append({'drag_from_list_accepted': 'PASS'})

        # Ordinary swipe in the list does not start a hold-drag.
        scroll = console.selector
        x, y = scroll.to_window(scroll.center_x, scroll.center_y)
        before_count = len(console.plan['placements'])
        yield from self.position_gesture((x, y), (x, y + 60))
        pointer(x, y, True)
        yield 0.02
        for dy in [15, 30, 45, 60]:
            pointer(x, y + dy)
            yield 0.02
        pointer(x, y + 60, False)
        yield 0.2
        assert not console.root.drag and len(console.plan['placements']) == before_count
        self.evidence.append({'swipe_not_drag': 'PASS'})
        # Performance window: no screenshots/file export during gestures.
        preparation_scrolls = []
        for _ in range(20):
            if console.selector.rows and min(console.selector.rows) >= 12:
                break
            x, y = scroll.to_window(scroll.center_x, scroll.y + scroll.height * 0.2)
            distance = scroll.height * 0.6
            yield from self.position_gesture((x, y), (x, y + distance))
            pointer(x, y)
            yield 0.06
            pointer(x, y, True)
            yield 0.02
            for step in range(1, 13):
                pointer(x, y + distance * step / 12)
                yield 0.02
            pointer(x, y + distance, False)
            yield 0.15
            preparation_scrolls.append(
                {
                    'scroll_y': scroll.scroll_y,
                    'first_index': min(scroll.rows),
                    'do_scroll_y': scroll.do_scroll_y,
                }
            )
        (out / 'scroll_preparation.json').write_text(
            json.dumps(preparation_scrolls, indent=2), encoding='utf-8', newline='\n'
        )
        assert min(console.selector.rows) >= 12, (
            'Performance must include the heterogeneous shape section, not just identical fixture rows'
        )
        profiles = []
        for direction in [1, -1, 1, -1]:
            metrics = self.debug.scroll_observer.metrics
            previous_ids = {g['touch_id'] for g in metrics.recent}
            x, y = scroll.to_window(scroll.center_x, scroll.center_y)
            yield from self.position_gesture((x, y), (x, y + direction * 54))
            pointer(x, y, True)
            yield 0.02
            for n in range(1, 19):
                pointer(x, y + direction * n * 3)
                yield 0.016
            pointer(x, y + direction * 54, False)
            yield from self.wait(
                lambda: metrics.current is None and not self.active_touches,
                'Measured console scroll did not settle',
                seconds=30,
            )
            # finish() moves rows into the retained gesture then clears the
            # transient profiler buffer. Read the actual completed gesture.
            measured = [
                g
                for g in metrics.recent
                if g['touch_id'] not in previous_ids
                and g['scroll'] == 'console_modules'
            ]
            assert measured, 'No actual completed console scroll measurement'
            for gesture in measured:
                profile = gesture.get('frame_profile', {})
                assert profile.get('rows'), 'Raw completed gesture rows missing'
                profiles.append(
                    {
                        'touch_id': gesture['touch_id'],
                        'scroll': gesture['scroll'],
                        'columns': profile['columns'],
                        'rows': [list(row) for row in profile['rows']],
                    }
                )
        (out / 'frame_profile.json').write_text(
            json.dumps(
                {
                    'profiles': profiles,
                    'scope': 'Only separate real-pointer scroll gestures; screenshot scenario outside this measurement.',
                },
                indent=2,
            ),
            encoding='utf-8',
            newline='\n',
        )
        # Check actual Kivy font layout after real scrolling, outside timing.
        # A functional PASS alone must not hide overflowing row text.
        text_bounds = []
        for rendered_identifier, rendered_name, widget in scroll.rendered_rows():
            if not widget.disabled and widget.opacity:
                widget.texture_update()
                bounds = {
                    'row_height': widget.height,
                    'texture_height': widget.texture_size[1],
                    'font_size': widget.font_size,
                    'width': widget.width,
                    'text_size': list(widget.text_size),
                    'padding': list(widget.padding),
                }
                text_bounds.append(bounds)
                assert widget.texture_size[1] <= widget.height, bounds
        assert text_bounds
        (out / 'row_text_bounds.json').write_text(
            json.dumps({'status': 'PASS', 'rows': text_bounds}, indent=2) + '\n',
            encoding='utf-8',
            newline='\n',
        )
        self.capture_view(out, 'console_2000')
        # Plan actions use real OS input. Async save completion is observed.
        # Filtering is fixture preparation; scrolling and remove use OS input.
        from copy import deepcopy

        removed_fixture = deepcopy(C.placement(console.plan, identifier))
        assert removed_fixture is not None, (identifier, console.plan['placements'])
        console.set_filter('shape_filter', 'SHAPE_HORIZONTAL_2')
        yield from self.wait(lambda: console.selector.rows, 'Filtered menu scenario')
        scroll = console.selector
        sx, sy = scroll.to_window(scroll.center_x, scroll.center_y)
        yield from self.position_gesture((sx, sy), (sx, sy))
        pointer(sx, sy)
        yield 0.1
        ctypes.windll.user32.mouse_event(0x0800, 0, 0, -120, 0)
        yield 0.4
        yield from self.wait(lambda: scroll._touch is None, 'Filtered scroll settled')
        before_scroll = scroll.scroll_y
        assert before_scroll < 1
        yield from self.tap_point(
            *self.cell(removed_fixture['row'], removed_fixture['column'])
        )
        yield from self.action('Aus Plan entfernen')
        yield from self.wait(
            lambda: (
                console.popup is not None
                and C.placement(console.plan, identifier) is None
            ),
            'Remove returns to console',
        )
        assert console.shape_filter == 'SHAPE_HORIZONTAL_2'
        assert abs(console.selector.scroll_y - before_scroll) < 1e-5, (
            before_scroll,
            console.selector.scroll_y,
        )
        self.capture_view(out, 'filtered_remove_preserves_list')
        self.evidence.append(
            {
                'filtered_remove_list_state': 'PASS',
                'scroll_y_before': before_scroll,
                'scroll_y_after': console.selector.scroll_y,
            }
        )
        assert (
            C.set_piece(
                console.plan,
                console.record(identifier),
                removed_fixture['row'],
                removed_fixture['column'],
            )
            is None
        )
        console.save()
        console.set_filter('shape_filter', None)
        yield 0.2
        original_id = console.plan['id']
        self.click(console.plan_button)
        yield 0.2
        yield from self.action('Kopieren')
        yield from self.wait(
            lambda: console.popup is not None and console.plan['id'] != original_id,
            'copy plan',
        )
        copied_id = console.plan['id']
        yield from self.wait(
            lambda: any(p['id'] == copied_id for p in console.store.plans), 'copy save'
        )
        assert len(console.plan['placements']) == 2
        self.click(console.plan_button)
        yield 0.2
        yield from self.action('Umbenennen')
        assert self.inventory_menu.settings.name_input.text.endswith('(Kopie)')
        self.capture_view(out, 'plan_name')
        yield from self.action('Abbrechen')
        assert console.popup is not None and console.plan['id'] == copied_id
        self.click(console.plan_button)
        yield 0.2
        yield from self.action('Alles leeren')
        yield from self.action('Abbrechen')
        assert len(console.plan['placements']) == 2
        self.click(console.plan_button)
        yield 0.2
        yield from self.action('Pläne öffnen')
        yield from self.wait(
            lambda: self.active_selector and self.active_selector[2].rendered_rows(),
            'plan selector',
        )
        self.click(self.active_selector[3])
        yield 0.25  # let the existing CI window-positioning callback start input
        yield from self.wait_click(
            lambda: console.popup is not None, 'selector cancel returns to console'
        )
        assert console.plan['id'] == copied_id
        self.click(console.plan_button)
        yield 0.2
        yield from self.action('Pläne öffnen')
        yield from self.wait(
            lambda: self.active_selector and self.active_selector[2].rendered_rows(),
            'plan selector reopen',
        )
        original = next(
            row
            for row in self.active_selector[2].rendered_rows()
            if row[0] == original_id
        )
        self.click(original[2])
        yield from self.wait(
            lambda: console.popup is not None and console.plan['id'] == original_id,
            'open original plan',
        )
        assert len(console.plan['placements']) == 2
        self.evidence.append(
            {'copy_rename_cancel_clear_cancel_selector_cancel_open': 'PASS'}
        )
        # Private synthetic file fixtures, never the user's files.
        import hashlib

        barrier = []
        self.inventory_menu.p.submit(lambda: None, lambda result: barrier.append(True))
        yield from self.wait(lambda: bool(barrier), 'Pending plan saves completed')
        path = console.store.path
        original_bytes = path.read_bytes()
        backup = path.with_suffix('.json.bak')
        if backup.exists():
            (out / 'plan_backup_before_missing.json').write_bytes(backup.read_bytes())
        backup.write_bytes(original_bytes)
        path.rename(out / 'plan_main_before_missing.json')
        console.close()
        console.store = None
        console.enter()
        yield from self.wait(
            lambda: console.popup is not None and console.store.recovered_from_backup,
            'Missing main uses backup',
        )
        self.click(console.plan_button)
        yield 0.2
        yield from self.action('Planhinweise')
        notices = [button.text for button in self.active_debug[1].values()]
        assert any('Sicherung' in text for text in notices)
        assert not any(
            str(path) in text or 'FileNotFoundError' in text for text in notices
        )
        self.capture_view(out, 'missing_plan_backup_notice')
        yield from self.action('Zurück')
        self.evidence.append({'missing_main_backup_german_notice': 'PASS'})
        future = json.loads(original_bytes)
        future['format_version'] = 2
        future_bytes = (json.dumps(future, ensure_ascii=False) + '\n').encode('utf-8')
        path.write_bytes(future_bytes)
        future_hash = hashlib.sha256(future_bytes).hexdigest()
        console.close()
        console.store = None
        console.enter()
        yield from self.wait(
            lambda: console.popup is not None and console.store.read_only,
            'Newer plan version guarded',
        )
        self.click(console.plan_button)
        yield 0.2
        yield from self.action('Plan löschen')
        yield from self.action('Löschen bestätigen')
        yield from self.wait(
            lambda: console.popup is not None and self.active_debug[0] is console.popup,
            'Newer file delete returns to console',
        )
        assert hashlib.sha256(path.read_bytes()).hexdigest() == future_hash
        assert any('neueren' in note for note in console.store.notices)
        self.capture_view(out, 'newer_plan_delete_returns')
        self.evidence.append(
            {
                'newer_plan_delete_preserves_file': 'PASS',
                'sha256_before': future_hash,
                'sha256_after': hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        )
        # Preserve the protected future file, then restore this runner's original
        # synthetic fixture before unrelated visual cases (no user data here).
        completed_writes = []
        self.inventory_menu.p.submit(
            lambda: None, lambda result: completed_writes.append(True)
        )
        yield from self.wait(
            lambda: bool(completed_writes), 'Future plan worker settled'
        )
        assert hashlib.sha256(path.read_bytes()).hexdigest() == future_hash
        path.rename(out / 'future_plan_file_after_test.json')
        path.write_bytes(original_bytes)
        console.store = C.ConsolePlanStore(self.user_data_dir).load()
        assert not console.store.read_only
        console.notice = ''
        # Full fixture is independently constructed through the unchanged core.
        full = C.new_plan('AKANE', 'Full synthetic fixture')
        for index, record in enumerate(self.inventory_menu.store.records[:10]):
            row, column = (
                (2 + index // 2, 1 + (index % 2) * 2)
                if index < 8
                else (2 + (index - 8) * 2, 5)
            )
            assert C.set_piece(full, record, row, column) is None
        console.plan = full
        console.refresh()
        yield 0.2
        assert console._summary['occupied'] == 20
        assert '20/20' in console.footer.text, console.footer.text
        (out / 'full_console_view_state.json').write_text(
            json.dumps(
                {
                    'occupied': console._summary['occupied'],
                    'footer': console.footer.text,
                    'expected': 20,
                },
                indent=2,
            )
            + '\n',
            encoding='utf-8',
            newline='\n',
        )
        self.capture_view(out, 'full_console_fixture')
        assert C.plan_summary(full, self.inventory_menu.store.records)['occupied'] == 20
        # Keep the existing 8-horizontal/2-vertical legacy regression above.
        # Also show the explicitly required TEN IDENTICAL shapes, unrotated.
        identical = C.new_plan('AKANE', 'Ten identical synthetic modules')
        identical['mask_id'] = 'CONSOLE_MASK_TYPE_2'
        vertical_records = [
            rec
            for rec in self.inventory_menu.store.records
            if console.shape(rec) == 'SHAPE_VERTICAL_2'
        ][:10]
        assert len(vertical_records) == 10
        for index, record in enumerate(vertical_records):
            assert (
                C.set_piece(identical, record, 2 if index < 5 else 4, index % 5 + 1)
                is None
            )
        console.plan = identical
        console.refresh()
        yield 0.2
        assert console._summary['occupied'] == 20 and len(identical['placements']) == 10
        assert (
            len({placement['shape_id'] for placement in identical['placements']}) == 1
        )
        self.capture_view(out, 'full_identical_console_fixture')
        self.evidence.append(
            {
                'full_ten_identical': 'PASS',
                'occupied': 20,
                'modules': 10,
                'distinct_shapes': 1,
            }
        )
        mixed = C.new_plan('AKANE', 'Mixed synthetic fixture')
        mixed['mask_id'] = 'CONSOLE_MASK_TYPE_2'
        used = set()
        for shape, row, column in [
            ('SHAPE_HORIZONTAL_3', 2, 1),
            ('SHAPE_HORIZONTAL_2', 2, 4),
            ('SHAPE_VERTICAL_3', 3, 1),
            ('SHAPE_HORIZONTAL_4', 3, 2),
            ('SHAPE_HORIZONTAL_4', 4, 2),
            ('SHAPE_HORIZONTAL_4', 5, 2),
        ]:
            record = next(
                rec
                for rec in self.inventory_menu.store.records
                if rec['id'] not in used and console.shape(rec) == shape
            )
            used.add(record['id'])
            assert C.set_piece(mixed, record, row, column) is None
        console.plan = mixed
        console.refresh()
        yield 0.2
        assert console._summary['occupied'] == 20 and len(mixed['placements']) == 6
        self.capture_view(out, 'full_mixed_console_fixture')
        self.evidence.append(
            {
                'full_mixed_console': 'PASS',
                'occupied': 20,
                'modules': 6,
                'distinct_shapes': 4,
            }
        )
        # Form UI is reached with real button presses; no direct dispatch.
        console.close()
        self.inventory_menu.edit(self.inventory_menu.store.records[0])
        yield 0.2
        yield from self.action('Form:')
        self.capture_view(out, 'shape_selection')
        yield 0.1
        texts = [b.text for b in self.active_debug[1].values()]
        assert not any('SHAPE_' in text for text in texts) and len(texts) == 14
        self.evidence.append(
            {
                'shape_labels_drawings': 'PASS',
                'modules': 2000,
                'size': size,
                'font': font,
            }
        )


app = ConsoleProbe()
app.run()
assert app.result['status'] == 'PASS', app.result
