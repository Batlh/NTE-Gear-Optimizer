"""Exercise the actual controller methods without a Kivy window."""

import ast
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).parents[1]


def methods(file, class_name, names, namespace):
    tree = ast.parse(
        (ROOT / 'src/nte_gear_optimizer_app' / file).read_text(encoding='utf-8')
    )
    cls = next(
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == class_name
    )
    selected = [
        node
        for node in cls.body
        if isinstance(node, ast.FunctionDef) and node.name in names
    ]
    assert len(selected) == len(names)
    module = ast.Module(
        body=[
            ast.ClassDef(
                name='Controller',
                bases=[],
                keywords=[],
                body=selected,
                decorator_list=[],
                type_params=[],
            )
        ],
        type_ignores=[],
    )
    exec(compile(ast.fix_missing_locations(module), file, 'exec'), namespace)
    return namespace['Controller']


class Trigger:
    def __init__(self):
        self.pending = False

    def __call__(self):
        self.pending = True

    def cancel(self):
        self.pending = False


class Selector:
    def __init__(self):
        self.entries = (('old horizontal', 'old-id'),)
        self.rows = {0: 'old-id'}
        self.scroll_y = 0.4
        self._geometry_trigger = Trigger()

    def viewport_anchor(self):
        return ('old-id', 7)

    def _geometry(self):
        self.rows = {
            index: identifier for index, (_, identifier) in enumerate(self.entries)
        }
        anchor = self._pending_anchor
        if anchor and anchor[0] == self.entries[0][1] and anchor[1] == 0:
            self.scroll_y = 1


def controller():
    cls = methods(
        'console_menu.py',
        'ConsoleMenu',
        {'set_filter', 'refresh'},
        {
            'perf_counter': lambda: 1.0,
            'dp': lambda n: n,
            'C': NS(character_geometry=lambda _: None),
        },
    )
    obj = cls()
    obj.popup = object()
    obj.shape_filter = obj.type_filter = None
    obj.plan = {'character_id': None, 'mask_id': None, 'name': 'synthetic'}
    obj.inventory = NS(store=NS(records=[], archived=(), checksum_matches=None))
    obj.presentation = NS(
        summary=lambda *a, **k: {'occupied': 0},
        rows=lambda *a: [{'record': {'id': 'new-id'}}],
        entries=lambda *a: [('new corner', 'new-id')],
        cards={},
        height_keys={},
        preparation_stats={},
    )
    obj.selector = Selector()
    obj.app = NS(debug=NS(performance=NS(record=lambda *a, **k: None)))
    obj.config_button = NS(text='')
    obj.plan_button = NS(text='')
    obj.footer = NS(text='', height=0)
    obj.board = NS(redraw=lambda: None)
    obj.notice = ''
    obj.selected = None
    obj.emit = lambda *a, **k: None
    obj.show = obj.refresh
    return obj


def test_changed_filter_rebinds_visible_rows_atomically_and_starts_at_top():
    obj = controller()
    obj.set_filter('shape_filter', 'SHAPE_CORNER_4')
    # A pointer/snapshot immediately after the callback must not see an ID absent
    # from the new controller map, even before the next deferred geometry tick.
    assert set(obj.selector.rows.values()) <= set(obj.row_by_id)
    assert list(obj.selector.rows.values()) == ['new-id']
    assert obj.selector._pending_anchor == ('new-id', 0)
    assert obj.selector.scroll_y == 1


def test_unchanged_filter_keeps_anchor_and_deferred_geometry():
    obj = controller()
    obj.shape_filter = 'SHAPE_CORNER_4'
    obj.set_filter('shape_filter', 'SHAPE_CORNER_4')
    assert obj.selector._pending_anchor == ('old-id', 7)
    assert obj.selector._geometry_trigger.pending


def test_inventory_menu_without_optional_observer_still_loads_and_opens():
    cls = methods(
        'inventory_menu.py', 'InventoryMenu', {'menu'}, {'perf_counter': lambda: 1.0}
    )
    obj = cls()
    obj.console = NS()
    calls = []
    obj._menu = lambda: calls.append('opened')
    obj.ensure = lambda callback: (calls.append('load'), callback())
    obj.menu()
    assert calls == ['load', 'opened']
