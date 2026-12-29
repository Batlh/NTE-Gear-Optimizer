"""Responsive, reconciled guide table; no calculation and no per-frame rebuilding."""

import json
from kivy.clock import Clock
from kivy.core.text import Label as CoreLabel
from .guide_layout import guide_columns, safe_stat_label
from kivy.metrics import dp, sp
from kivy.uix.label import Label
from .reconcile_layout import ReconcileLayout
from .design_tokens import rgba


class GuideTable(ReconcileLayout):
    def __init__(self, **kw):
        super().__init__(orientation='vertical', size_hint_y=None, spacing=dp(8), **kw)
        self.bind(minimum_height=self.setter('height'))
        self.widgets = {}
        self.model = None
        self.signature = None
        self.trigger = Clock.create_trigger(self.refresh, 0)
        self.bind(width=lambda *_: self.trigger())

    def set_model(self, model):
        self.model = model
        self.trigger()

    def label(self, key, text, *, small=False, bold=False, right=False, accent=False):
        w = self.widgets.get(key)
        if w is None:
            w = Label(
                font_name='NTEText',
                size_hint_y=None,
                halign='right' if right else 'left',
                valign='top',
            )
            w.bind(
                width=lambda a, width: setattr(a, 'text_size', (max(1, width), None))
            )
            w.bind(texture_size=lambda a, size: setattr(a, 'height', size[1] + dp(4)))
            self.widgets[key] = w
        w.font_size = sp(12 if small else 15)
        w.bold = bold
        w.color = rgba('accent_text' if accent else 'muted' if small else 'text')
        if w.text != text:
            w.text = text
        return w

    def box(self, key, horizontal=False):
        w = self.widgets.get(key)
        if w is None:
            w = ReconcileLayout(
                orientation='horizontal' if horizontal else 'vertical',
                size_hint_y=None,
                spacing=dp(8 if horizontal else 2),
            )
            w.bind(minimum_height=w.setter('height'))
            self.widgets[key] = w
        w.begin_refresh()
        return w

    def refresh(self, *_):
        if self.model is None:
            return
        m = self.model
        n = len(m['columns'])
        font = CoreLabel(font_name='NTEText', font_size=sp(15), bold=True)

        def measure(text):
            return font.get_extents(str(text))[0]

        stacked, widths = guide_columns(m, self.width, measure, dp(8))
        signature = (
            json.dumps(m, sort_keys=True, ensure_ascii=False),
            stacked,
            self.width,
            sp(15),
        )
        if signature == self.signature:
            return
        self.signature = signature
        self.begin_refresh()
        if m['empty']:
            self.add_widget(self.label('empty', m['empty'], small=True))
            self.end_refresh()
            return
        self.add_widget(self.label('source', m['source'], small=True))
        groups = [[i] for i in range(n)] if stacked and n > 1 else [list(range(n))]
        for g, indices in enumerate(groups):
            if stacked and n > 1:
                self.add_widget(
                    self.label(
                        ('profile', g),
                        m['columns'][indices[0]]['profile_name'],
                        bold=True,
                        accent=True,
                    )
                )
            header = self.box(('header', g), True)
            header.add_widget(self.label(('stathead', g), 'Wert', small=True))
            for i in indices:
                heading = 'Ziel' if stacked else m['columns'][i]['label']
                header.add_widget(
                    self.label(
                        ('head', g, i), heading, bold=True, right=True, accent=True
                    )
                )
            # Reconcile first: children still belong to the previous model
            # until end_refresh(), e.g. two profiles changing to one.
            header.end_refresh()
            for index, child in enumerate(reversed(header.children)):
                child.size_hint_x = None if widths is not None else 1
                if widths is not None:
                    child.width = widths[index]
            self.add_widget(header)
            for ri, row in enumerate(m['rows']):
                outer = self.box(('row', g, ri), True)
                stat_width = (
                    widths[0] if widths else max(dp(1), (self.width - dp(8)) / 2)
                )
                outer.add_widget(
                    self.label(
                        ('stat', g, ri),
                        safe_stat_label(row['label'], stat_width, measure),
                    )
                )
                for i in indices:
                    cell = row['cells'][i]
                    box = self.box(('cell', g, ri, i))
                    box.add_widget(
                        self.label(
                            ('value', g, ri, i), cell['value'], bold=True, right=True
                        )
                    )
                    if cell['note']:
                        box.add_widget(
                            self.label(
                                ('note', g, ri, i), cell['note'], small=True, right=True
                            )
                        )
                    if cell['source_note']:
                        box.add_widget(
                            self.label(
                                ('source-note', g, ri, i),
                                cell['source_note'],
                                small=True,
                                right=True,
                            )
                        )
                    box.end_refresh()
                    outer.add_widget(box)
                outer.end_refresh()
                for index, child in enumerate(reversed(outer.children)):
                    child.size_hint_x = None if widths is not None else 1
                    if widths is not None:
                        child.width = widths[index]
                self.add_widget(outer)
        for i, note in enumerate(m['notes']):
            self.add_widget(self.label(('shared', i), note, small=True))
        self.add_widget(self.label('footnote', m['footnote'], small=True))
        self.end_refresh()
