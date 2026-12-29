"""Exercise the actual GuideTable.refresh across retained-column transitions.

No Kivy dependency or local window: the double preserves the real documented
pending/children split, and errors when widths address previous-model children.
"""

import ast
import json
from pathlib import Path
from types import SimpleNamespace

from nte_gear_optimizer_app.guide_layout import guide_columns, safe_stat_label


class Box:
    def __init__(self):
        self.children = []

    def begin_refresh(self):
        self.pending = []

    def add_widget(self, widget):
        self.pending.append(widget)

    def end_refresh(self):
        self.children = list(reversed(self.pending))


def test_actual_refresh_reconciles_columns_before_assigning_widths():
    path = (
        Path(__file__).parents[1] / 'src/nte_gear_optimizer_app/guide_table_widget.py'
    )
    cls = next(
        n
        for n in ast.parse(path.read_text(encoding='utf-8')).body
        if isinstance(n, ast.ClassDef)
    )
    method = next(
        n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == 'refresh'
    )
    scope = {
        'CoreLabel': lambda **_: SimpleNamespace(
            get_extents=lambda text: (len(text) * 7, 18)
        ),
        'guide_columns': guide_columns,
        'safe_stat_label': safe_stat_label,
        'dp': lambda n: n,
        'sp': lambda n: n,
        'json': json,
    }
    exec(compile(ast.Module(body=[method], type_ignores=[]), str(path), 'exec'), scope)
    table = Box()
    table.width = 1200
    table.signature = None
    table.widgets = {}

    def label(key, text, **_):
        widget = table.widgets.setdefault(key, SimpleNamespace())
        widget.text = text
        return widget

    def box(key, *_):
        widget = table.widgets.setdefault(key, Box())
        widget.begin_refresh()
        return widget

    table.label = label
    table.box = box
    for count in (2, 1, 3, 1, 0, 2):
        table.model = {
            'columns': [
                {'label': 'P' + str(i), 'profile_name': 'Profile'} for i in range(count)
            ],
            'rows': [
                {
                    'label': 'ANG',
                    'cells': [
                        {'value': str(i), 'note': '', 'source_note': ''}
                        for i in range(count)
                    ],
                }
            ],
            'empty': '',
            'source': 'test',
            'notes': [],
            'footnote': 'unchanged',
        }
        scope['refresh'](table)
        _, widths = guide_columns(
            table.model, table.width, lambda text: len(text) * 7, 8
        )
        for key in (('header', 0), ('row', 0, 0)):
            actual = list(reversed(table.widgets[key].children))
            assert len(actual) == count + 1
            assert [w.width for w in actual] == widths
            assert all(w.size_hint_x is None for w in actual)
        assert [w.text for w in reversed(table.widgets[('header', 0)].children)] == [
            'Wert'
        ] + ['P' + str(i) for i in range(count)]
