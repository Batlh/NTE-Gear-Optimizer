"""Exercise production fixed-pool viewport methods without local Kivy/GL."""

import ast
from pathlib import Path
from math import ceil, floor
from types import SimpleNamespace
from weakref import ref


def production():
    p = Path(__file__).parents[1] / 'src/nte_gear_optimizer_app/inventory_selector.py'
    nodes = [
        n
        for n in ast.parse(p.read_text(encoding='utf-8')).body
        if isinstance(n, (ast.ClassDef, ast.FunctionDef))
    ]
    scope = {
        'ceil': ceil,
        'floor': floor,
        'ref': ref,
        'dp': lambda x: x,
        'ResponsiveScrollView': object,
    }
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(p), 'exec'), scope)
    return scope


class Row:
    def refresh_view_attrs(self, rv, index, data):
        self.option_index = index
        for k, v in data.items():
            setattr(self, k, v)


def pool():
    c = production()['InventorySelector']
    o = c.__new__(c)
    o.entries = tuple((f'row{i}', i) for i in range(2002))
    o.current = None
    o.height = 500
    o.stride = 100
    o.scroll_y = 1
    o.pool = [Row() for _ in range(8)]
    o.rows = {}
    o.geometry_active = False
    o.layout_manager = SimpleNamespace(height=200200)
    o.pool_stats = {'viewport_updates': 0, 'unchanged_viewport': 0, 'rebinds': 0}
    o._geometry_trigger = lambda: None
    return o


def test_subrow_motion_does_not_rebind_or_layout():
    o = pool()
    o._viewport_changed()
    before = o.pool_stats['rebinds']
    identities = {i: id(w) for i, w in o.rows.items()}
    for pixels in range(1, 90):
        o.scroll_y = 1 - pixels / 199700
        o._viewport_changed()
    assert o.pool_stats['rebinds'] == before and identities == {
        i: id(w) for i, w in o.rows.items()
    }
    assert o.pool_stats['unchanged_viewport'] == 89


def test_large_scroll_and_reverse_keep_bounded_pool_and_correct_identity():
    o = pool()
    widgets = {id(w) for w in o.pool}
    for position in [1, 0.5, 0, 0.8, 1]:
        o.scroll_y = position
        o._viewport_changed()
        assert len(o.rows) <= 8
        assert all(
            w.value == i and w.name == f'row{i}' and id(w) in widgets
            for i, w in o.rows.items()
        )
    assert set(o.rows) == set(range(7))


def test_pool_geometry_reentrance_defers_until_pool_ready():
    o = pool()
    o.geometry_active = True
    o._viewport_changed()
    assert not o.rows
    o.geometry_active = False
    o.pool = []
    calls = []
    o._geometry_trigger = lambda: calls.append(True)
    o._viewport_changed()
    assert calls and not o.rows


def test_range_covers_viewport_at_every_extreme_without_2000_cap():
    visible = production()['visible_indexes']
    assert visible(0, 500, 100, 1) == ()
    assert 2001 in visible(2002, 500, 100, 0)
    assert 99999 in visible(100000, 500, 100, 0)
    assert visible(3, 500, 100, 1) == (0, 1, 2)
