"""Hosted real-pointer presented-frame probe shared by every measured revision."""

from pathlib import Path
from types import SimpleNamespace
import ctypes, functools, hashlib, json, os, sys, time, traceback, math

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
ROOT, OUT, FIXTURES = map(Path, sys.argv[1:4])
MODE = sys.argv[4]
OUT.mkdir(parents=True, exist_ok=False)
PROBE_SIZE = os.environ.get('NTE_D5C_PROBE_SIZE', '411x860')
PROBE_FONT = os.environ.get('NTE_D5C_PROBE_FONT', '1')
os.environ.update(KIVY_METRICS_DENSITY='1', KIVY_METRICS_FONTSCALE=PROBE_FONT)
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tools')]
source = ROOT / 'tools/d1_console_windows.py'
sys.argv = [str(source), PROBE_SIZE, PROBE_FONT]
prefix = source.read_text(encoding='utf-8').split('\napp = ConsoleProbe()')[0]
prefix = prefix.replace(
    "base = root / 'build/d1_console_windows'",
    'base = Path(' + repr(str(OUT / 'helper')) + ')',
)
ns = {'__name__': '_shared_frame_probe', '__file__': str(source)}
exec(compile(prefix, str(source), 'exec'), ns)
Base, Window, Clock = ns['ConsoleProbe'], ns['Window'], ns['Clock']
from nte_gear_optimizer_app import console_plans as C
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.inventory_canonical import seal
from kivy.graphics import Color, Rectangle
from kivy.graphics.opengl import glReadPixels, GL_RGBA, GL_UNSIGNED_BYTE
from kivy.base import EventLoop

ACTIVE = None


def wrap(cls, name, section):
    original = getattr(cls, name)

    @functools.wraps(original)
    def measured(self, *args, **kwargs):
        start = time.perf_counter()
        cache = getattr(self, '_height_cache', None)
        misses = cache.misses if cache is not None else None
        try:
            return original(self, *args, **kwargs)
        finally:
            if ACTIVE is not None and ACTIVE.pending is not None:
                span = {'section': section, 'start': start, 'end': time.perf_counter()}
                if section == 'card_preparation':
                    span['preparation_counts'] = dict(
                        getattr(
                            getattr(self, 'presentation', self), 'preparation_stats', {}
                        )
                    )
                if section == 'height_and_geometry' and cache is not None:
                    span['cards_measured_this_call'] = cache.misses - misses
                    span['cards_present'] = len(self.cards)
                ACTIVE.pending['spans'].append(span)

    setattr(cls, name, measured)


from nte_gear_optimizer_app.console_menu import ConsoleMenu
from nte_gear_optimizer_app.console_presentation import ConsolePresentation
from nte_gear_optimizer_app.inventory_selector import InventorySelector
from nte_gear_optimizer_app.console_widgets import ConsoleModuleRow

from nte_gear_optimizer_app.console_widgets import ConsoleBoard
from kivy.uix.modalview import ModalView
from kivy.uix.label import Label

wrap(ConsoleBoard, 'redraw', 'board_rebuild')
wrap(ConsolePresentation, 'rows', 'module_rows')
wrap(ConsolePresentation, 'summary', 'summary')
wrap(ModalView, 'open', 'modal_open')
wrap(ModalView, 'dismiss', 'modal_close')
wrap(Label, 'texture_update', 'label_texture')
wrap(ConsoleMenu, 'refresh', 'refresh')
wrap(ConsoleMenu, 'drop', 'action_place')
wrap(ConsoleMenu, 'remove', 'action_remove')
wrap(ConsolePresentation, 'entries', 'card_preparation')
try:
    from nte_gear_optimizer_app.console_action_snapshot import ConsoleActionSnapshot

    wrap(ConsoleActionSnapshot, 'update', 'card_preparation')
except ModuleNotFoundError:
    pass  # Historical sources have their unchanged entries() path above.

try:
    from nte_gear_optimizer_app.inventory_card_widgets import (
        InventoryCardRow,
        InventoryCardSelector,
    )

    wrap(InventoryCardSelector, '_geometry', 'height_and_geometry')
    wrap(InventoryCardRow, 'refresh_view_attrs', 'row_fill')
    wrap(InventoryCardRow, '_sizes', 'row_textures')
except ModuleNotFoundError:
    wrap(InventorySelector, '_geometry', 'height_and_geometry')
    wrap(ConsoleModuleRow, 'refresh_view_attrs', 'row_fill')


def instructions(canvas):
    for item in canvas.children:
        yield item
        if hasattr(item, 'children'):
            yield from instructions(item)


class Probe(Base):
    @property
    def user_data_dir(self):
        return str(OUT / 'app_data')

    def build(self):
        self.samples = []
        self.pixel_templates = {}
        self.pending = None
        self.frame_number = 0
        self.draw_start = None
        self.fixture_hashes = {}
        self.seed('A')
        return super(Base, self).build()

    def seed(self, group):
        from nte_gear_optimizer_app.viewmodel import ComparisonViewModel

        raw = (FIXTURES / (group + '.json')).read_bytes()
        self.fixture_hashes[group] = hashlib.sha256(raw).hexdigest()
        records = json.loads(raw)
        catalog = ComparisonViewModel().catalog
        InventoryStore(self.user_data_dir, catalog, 'SYNTHETIC_2D5C').commit(
            records=records
        )
        plan = C.new_plan('AKANE', 'Synthetic benchmark')
        C.ConsolePlanStore(self.user_data_dir).put(plan)

    def on_start(self):
        global ACTIVE
        ACTIVE = self
        super().on_start()
        Window.bind(
            on_touch_down=self.touch_started,
            on_touch_up=self.touch_released,
            on_draw=self.draw_started,
        )
        self.original_flip = Window.flip
        Window.flip = self.presented_flip

    def touch_released(self, window, touch):
        if self.pending is not None and self.pending.get('release') is None:
            self.pending['release'] = time.perf_counter()
        return False

    def touch_started(self, window, touch):
        if self.pending is not None and self.pending['touch'] is None:
            self.pending['touch'] = time.perf_counter()
            self.pending['first_frame'] = self.frame_number

    def draw_started(self, *args):
        self.draw_start = time.perf_counter()

    def row(self):
        c = self.inventory_menu.console
        return next(
            (
                w
                for ident, _, w in c.selector.rendered_rows()
                if ident == self.pending['item']
            ),
            None,
        )

    def drawn(self):
        p = self.pending
        c = self.inventory_menu.console
        want = p['action'] == 'place'
        rgba = (0.23, 0.52, 0.33) if want else (0.12, 0.16, 0.21)
        rectangles = []
        color = None
        for inst in c.board.canvas.children:
            if isinstance(inst, Color):
                color = tuple(inst.rgba[:3])
            elif isinstance(inst, Rectangle):
                rectangles.append((inst, color))
        board = True
        for row, col in p['cells']:
            x, y = c.board.origin(row, col)
            u = c.board.width / 5
            hit = next(
                (
                    color
                    for rect, color in rectangles
                    if rect.pos[0] <= x + u / 2 <= rect.pos[0] + rect.size[0]
                    and rect.pos[1] <= y + u / 2 <= rect.pos[1] + rect.size[1]
                ),
                None,
            )
            board &= (
                hit is not None and max(abs(a - b) for a, b in zip(hit, rgba)) < 0.01
            )
        widget = self.row()
        label = getattr(widget, 'parts', {}).get('notes', widget) if widget else None
        text = getattr(getattr(label, '_label', None), 'text', '') if label else ''
        target = 'im Plan' if want else 'passt noch'
        other = 'passt noch' if want else 'im Plan'
        bound = []
        if label is not None and label.texture is not None:
            bound = [
                r
                for r in instructions(label.canvas)
                if isinstance(r, Rectangle)
                and r.texture is label.texture
                and min(r.size) > 0
            ]
        row_ok = bool(
            label is not None
            and target in text
            and other not in text
            and bound
            and label.texture.id > 0
        )
        modal_ok = (
            want or self.active_debug is not None and self.active_debug[0] is c.popup
        )
        return bool(board), bool(row_ok), bool(modal_ok), label, bound

    def pixel_template(self, label, rect):
        c = self.inventory_menu.console

        def window_bounds(widget):
            x, y = widget.to_window(*widget.pos)
            return x, y, x + widget.width, y + widget.height

        clips = [window_bounds(c.selector), window_bounds(c.viewport)]
        clip = [
            max(0, *(v[0] for v in clips)),
            max(0, *(v[1] for v in clips)),
            min(Window.width, *(v[2] for v in clips)),
            min(Window.height, *(v[3] for v in clips)),
        ]
        texture = label.texture
        tw, th = texture.size
        rgba = bytes(texture.pixels)
        uv = rect.tex_coords
        ink, clear = [], []
        occupied = []
        for ty in range(th):
            sy = ((ty + 0.5) / th - uv[1]) / (uv[7] - uv[1])
            if 0 <= sy <= 1 and any(
                rgba[(ty * tw + tx) * 4 + 3] >= 32 for tx in range(tw)
            ):
                occupied.append(sy)
        assert occupied, 'Status texture contains no visible glyphs'
        # Locate the actual lowest glyph line, not the texture's padding.
        # Wrapped rows can have a whole empty padding band at the bottom.
        lower = min(occupied)
        upper = min(1, lower + label.font_size * 1.35 / rect.size[1])
        for ty in range(th):
            ny = (ty + 0.5) / th
            sy = (ny - uv[1]) / (uv[7] - uv[1])
            if not lower <= sy <= upper:
                continue
            for tx in range(tw):
                k = (ty * tw + tx) * 4
                sx = ((tx + 0.5) / tw - uv[0]) / (uv[2] - uv[0])
                if not 0 <= sx <= 1:
                    continue
                x, y = label.to_window(
                    rect.pos[0] + sx * rect.size[0],
                    rect.pos[1] + sy * rect.size[1],
                )
                if not (
                    clip[0] <= math.floor(x) < clip[2]
                    and clip[1] <= math.floor(y) < clip[3]
                ):
                    continue
                if rgba[k + 3] >= 32:
                    ink.append(
                        {
                            'sx': sx,
                            'sy': sy,
                            'rgb': [
                                round(rgba[k + n] * label.color[n]) for n in range(3)
                            ],
                            'kind': 'ink',
                        }
                    )
                elif (
                    rgba[k + 3] == 0
                    and 1 <= tx < tw - 1
                    and 1 <= ty < th - 1
                    and all(
                        rgba[((ty + dy) * tw + tx + dx) * 4 + 3] == 0
                        for dy in (-1, 0, 1)
                        for dx in (-1, 0, 1)
                    )
                ):
                    clear.append(
                        {
                            'sx': sx,
                            'sy': sy,
                            'rgb': [round(v * 255) for v in label.color[:3]],
                            'kind': 'clear',
                        }
                    )
        assert len(ink) >= 8, 'Insufficient visible status glyph points'
        left, right = min(v['sx'] for v in ink), max(v['sx'] for v in ink)
        low, high = min(v['sy'] for v in ink), max(v['sy'] for v in ink)
        clear = [
            v for v in clear if left <= v['sx'] <= right and low <= v['sy'] <= high
        ]
        assert len(clear) >= 4, 'Insufficient contrasting status background points'

        def spread(values, count):
            return [
                values[round(i * (len(values) - 1) / (min(count, len(values)) - 1))]
                for i in range(min(count, len(values)))
            ]

        points = spread(ink, 96) + spread(clear, 48)
        # Texture RGB is not framebuffer RGB: fractional placement, linear
        # sampling and blending change it. Calibrate actual window pixels only
        # in the excluded warmup, then keep the locations and RGB fixed. Later
        # frames are tested without consulting the row's text/texture predicate.
        for point in points:
            x, y = label.to_window(
                rect.pos[0] + point['sx'] * rect.size[0],
                rect.pos[1] + point['sy'] * rect.size[1],
            )
            point['window_xy'] = [math.floor(x), math.floor(y)]
            point['visible_clip'] = clip
            point['rgb'] = list(
                bytes(
                    glReadPixels(*point['window_xy'], 1, 1, GL_RGBA, GL_UNSIGNED_BYTE)
                )[:3]
            )
        return points

    def pixels(self, label, rects, template):
        p = self.pending
        c = self.inventory_menu.console
        want = p['action'] == 'place'
        expected = (0.23, 0.52, 0.33) if want else (0.12, 0.16, 0.21)
        cells = []
        for row, col in p['cells']:
            x, y = c.board.origin(row, col)
            u = c.board.width / 5
            xx, yy = c.board.to_window(x + u / 2, y + u / 2)
            pixel = bytes(
                glReadPixels(
                    math.floor(xx), math.floor(yy), 1, 1, GL_RGBA, GL_UNSIGNED_BYTE
                )
            )
            cells.append(
                {
                    'cell': [row, col],
                    'rgb': list(pixel[:3]),
                    'expected_rgb': [round(v * 255) for v in expected],
                }
            )
        grid_ok = all(
            max(abs(a - b) for a, b in zip(v['rgb'], v['expected_rgb'])) <= 10
            for v in cells
        )
        points = []
        for point in template:
            actual = bytes(
                glReadPixels(*point['window_xy'], 1, 1, GL_RGBA, GL_UNSIGNED_BYTE)
            )[:3]
            distance = max(abs(a - b) for a, b in zip(actual, point['rgb']))
            good = distance <= 2
            points.append(
                {
                    'kind': point['kind'],
                    'rgb': list(actual),
                    'expected_rgb': point['rgb'],
                    'window_xy': point['window_xy'],
                    'visible_clip': point['visible_clip'],
                    'match': good,
                }
            )
        return grid_ok and all(v['match'] for v in points), {
            'cells': cells,
            'status_points': points,
            'status_match': all(v['match'] for v in points),
            'status_different_points': sum(not v['match'] for v in points),
        }

    def presented_flip(self, *args, **kwargs):
        p = self.pending
        self.frame_number += 1
        match = False
        finished = False
        before = time.perf_counter()
        if MODE == 'pixels' and p is not None and p['touch'] is None:
            key = (p['group'], p['position'], p['action'])
            template = self.pixel_templates.get(key)
            if template is not None:
                _, proof = self.pixels(None, None, template)
                p['prestate_pixel_proof'] = proof
        if p is not None and p['touch'] is not None:
            board, row, modal, label, rects = self.drawn()
            if self.draw_start is not None:
                p['spans'].append(
                    {
                        'section': 'draw_dispatch',
                        'start': self.draw_start,
                        'end': before,
                    }
                )
            f = {
                'frame': self.frame_number - p['first_frame'],
                'board': board,
                'row': row,
                'modal': modal,
            }
            if p['board_frame'] is None and board:
                p['board_frame'] = f['frame']
            if p['row_frame'] is None and row:
                p['row_frame'] = f['frame']
            match = board and row and modal
            if match and p.get('predicate_frame') is None:
                p['predicate_frame'] = f['frame']
            if MODE == 'pixels':
                key = (p['group'], p['position'], p['action'])
                # Excluded warmup calibrates actual target window pixels.
                # Counted samples require a separately captured negative
                # prestate, then independently inspect every drawn frame.
                if key not in self.pixel_templates and match:
                    self.pixel_templates[key] = self.pixel_template(label, rects[-1])
                    p['calibration'] = True
                template = self.pixel_templates.get(key)
                if template is not None:
                    pixel, proof = self.pixels(label, rects, template)
                    f['pixels_match'] = pixel
                    f['pixel_proof'] = proof
                    if pixel and p.get('pixel_frame') is None:
                        p['pixel_frame'] = f['frame']
                finished = (
                    p.get('predicate_frame') is not None
                    and p.get('pixel_frame') is not None
                )
            else:
                finished = match
            p['frames'].append(f)
        result = self.original_flip(*args, **kwargs)
        if finished:
            ended = time.perf_counter()
            p['total_ms'] = (ended - p['touch']) * 1000
            assert p.get('release') is not None, 'Missing real touch-up event'
            p['after_release_ms'] = (ended - p['release']) * 1000
            p['matching_frame'] = p['predicate_frame']
            p['output_endpoint'] = ended
            p['swap_call_ms'] = (ended - before) * 1000
            if MODE == 'pixels':
                p['pixel_failure'] = p['pixel_frame'] != p['matching_frame']
            self.samples.append(p)
            self.pending = None
        return result

    def pointer(self, x, y, pressed=None):
        ns['pointer'](x, y, pressed)

    def tap(self, x, y, armed=False):
        if armed and MODE == 'pixels' and not self.pending['warmup']:
            Window.canvas.ask_update()
            yield from self.wait(
                lambda: self.pending.get('prestate_pixel_proof') is not None,
                'Independent negative prestate framebuffer',
            )
            assert (
                self.pending['prestate_pixel_proof']['status_different_points'] >= 8
            ), 'Status pixel template does not distinguish the previous state'
        yield from self.position_gesture((x, y), (x, y))
        self.pointer(x, y)
        yield from self.wait(
            lambda: (
                abs(Window.mouse_pos[0] - x) <= 2 and abs(Window.mouse_pos[1] - y) <= 2
            ),
            'SDL pointer motion',
            2,
        )
        self.pointer(x, y, True)
        yield 0.008
        self.pointer(x, y, False)
        yield 0.025

    def arm(self, group, pos, action, identifier, cells, warmup):
        self.pending = {
            'group': group,
            'position': pos,
            'action': action,
            'item': identifier,
            'cells': list(cells),
            'warmup': warmup,
            'touch': None,
            'first_frame': self.frame_number,
            'board_frame': None,
            'row_frame': None,
            'spans': [],
            'frames': [],
        }
        before = self.drawn()
        assert not all(before[:3]), 'Prestate already equals requested displayed state'

    def completed(self):
        deadline = time.perf_counter() + 2
        while self.pending is not None:
            assert time.perf_counter() < deadline, (
                'New complete displayed state absent after 2 seconds'
            )
            yield 0.001
        if MODE == 'pixels':
            last = self.samples[-1]
            assert (
                not last.get('pixel_failure')
                and last['pixel_frame'] == last['matching_frame']
            ), 'Independent pixel/marker frame mismatch; full evidence in result.json'

    def ensure_console(self):
        self.inventory_menu.console.enter()
        yield from self.wait(
            lambda: (
                self.inventory_menu.console.popup is not None
                and bool(self.inventory_menu.console.selector.rendered_rows())
            ),
            'Console ready',
        )

    def scenarios(self):
        yield 0.3
        # Disable only in this CI driver, with the same actual SDL proof for
        # every revision. Production VSync policy and measurement files intact.
        policy = self.debug.variants.policy
        policy.enabled = False
        policy.ready = False
        policy.original_fps = 0
        self.debug.variants.prepare_vsync = lambda reason: None
        Clock._max_fps = 0
        swap = policy.swap.set(0)
        assert swap.get('interval') == 0, swap
        self.vsync_start = swap
        self.inventory_menu.ensure(lambda: None)
        yield from self.wait(
            lambda: (
                self.inventory_menu.store is not None
                and not self.inventory_menu.loading
            ),
            'Loaded inventory',
            60,
        )
        groups = 'ABE' if os.environ.get('NTE_D5D_SCALING') == '1' else 'AB'
        for group in groups:
            if group != 'A':
                self.inventory_menu.console.close()
                self.seed(group)
                self.inventory_menu.store = None
                self.inventory_menu.console.store = None
                self.inventory_menu.ensure(lambda: None)
                yield from self.wait(
                    lambda: (
                        self.inventory_menu.store is not None
                        and not self.inventory_menu.loading
                    ),
                    'Reload fixture',
                    60,
                )
            yield from self.ensure_console()
            c = self.inventory_menu.console
            for position in (0, 350):
                for iteration in range(12):
                    c.plan['placements'] = []
                    c.selected = None
                    c.refresh()
                    yield 0.08
                    extent = max(
                        0,
                        len(c.selector.entries) * c.selector.stride - c.selector.height,
                    )
                    c.selector.scroll_y = 1 - min(
                        1, position * c.selector.stride / max(1, extent)
                    )
                    yield 0.08
                    ident = c.selector.entries[position][1]
                    widget = next(
                        w for key, _, w in c.selector.rendered_rows() if key == ident
                    )
                    x, y = widget.to_window(widget.center_x, widget.center_y)
                    yield from self.tap(x, y)
                    yield from self.wait(
                        lambda: c.selected == ident, 'Select module with native tap'
                    )
                    target = next(
                        iter(C.possible_places(c.plan, ident, c.shape(c.record(ident))))
                    )
                    cells = sorted(C.occupied(c.shape(c.record(ident)), *target))
                    r, col = min(cells)
                    x, y = self.cell(r, col)
                    self.arm(group, position, 'place', ident, cells, iteration < 2)
                    yield from self.tap(x, y, True)
                    yield from self.completed()
                    yield from self.tap(x, y)
                    yield from self.wait(
                        lambda: (
                            self.active_debug
                            and 'Aus Plan entfernen' in self.active_debug[1]
                        ),
                        'Real placed-module dialog',
                    )
                    button = self.active_debug[1]['Aus Plan entfernen']
                    xx, yy = button.to_window(button.center_x, button.center_y)
                    self.arm(group, position, 'remove', ident, cells, iteration < 2)
                    yield from self.tap(xx, yy, True)
                    yield from self.completed()
        self.vsync_end = policy.swap.read()
        assert self.vsync_end['interval'] == 0

    def finish(self):
        global ACTIVE
        ACTIVE = None
        if self.pending is not None:
            self.result['pending'] = self.pending
        self.result.update(
            samples=self.samples,
            mode=MODE,
            fixture_hashes=self.fixture_hashes,
            vsync_start=getattr(self, 'vsync_start', None),
            vsync_end=getattr(self, 'vsync_end', None),
            scope='Actual OS input to first matching swapped window frame; not physical display latency',
            legacy_metrics=[
                e
                for e in self.debug.journal.events()
                if e.get('operation')
                in ('touch_to_response_frame', 'touch_to_action_frame')
            ],
        )
        (OUT / 'result.json').write_text(
            json.dumps(self.result, ensure_ascii=False, indent=2) + '\n',
            encoding='utf-8',
            newline='\n',
        )
        if self.result['status'] != 'PASS':
            try:
                Window.screenshot(name=str(OUT / 'failure.png'))
            except Exception:
                pass
        Window.flip = self.original_flip
        self.stop()


app = Probe()
try:
    app.run()
finally:
    if not (OUT / 'result.json').exists():
        (OUT / 'result.json').write_text(
            json.dumps(
                {
                    'status': 'FAIL',
                    'samples': getattr(app, 'samples', []),
                    'pending': getattr(app, 'pending', None),
                    'traceback': traceback.format_exc(),
                },
                indent=2,
            )
            + '\n',
            encoding='utf-8',
            newline='\n',
        )
assert app.result['status'] == 'PASS', (
    'Hosted probe failed; full result.json retained: '
    + str(OUT / 'result.json')
    + '\n'
    + str(app.result.get('traceback', ''))[-1800:]
)
