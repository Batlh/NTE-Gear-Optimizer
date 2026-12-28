"""Responsive, reconciled guide table; no calculation and no per-frame rebuilding."""

import json
from kivy.clock import Clock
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
            # Width may stay at Kivy's initial 100 px; initialize wrapping
            # even if no width-change event is dispatched.
            w.text_size = (max(1, w.width), None)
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
        stacked = n >= 3 or self.width < dp(330) or self.width < sp(330)
        signature = (json.dumps(m, sort_keys=True, ensure_ascii=False), stacked)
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
            header.end_refresh()
            self.add_widget(header)
            for ri, row in enumerate(m['rows']):
                outer = self.box(('row', g, ri), True)
                outer.add_widget(self.label(('stat', g, ri), row['label']))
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
                self.add_widget(outer)
        for i, note in enumerate(m['notes']):
            self.add_widget(self.label(('shared', i), note, small=True))
        self.add_widget(self.label('footnote', m['footnote'], small=True))
        self.end_refresh()
