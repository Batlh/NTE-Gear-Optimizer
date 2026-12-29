"""Shared self-drawn module cells; no game images."""

from kivy.uix.widget import Widget
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp


class ShapeGlyph(Widget):
    def __init__(self, cells=(), **kwargs):
        super().__init__(**kwargs)
        self.cells = list(cells)
        self.rectangles = []
        with self.canvas:
            Color(0.44, 0.8, 0.44, 1)
            for _ in range(25):
                self.rectangles.append(Rectangle(size=(0, 0)))
        self.bind(pos=self.redraw, size=self.redraw)
        self.redraw()

    def redraw(self, *_):
        rows = max([r for r, c in self.cells] or [1])
        cols = max([c for r, c in self.cells] or [1])
        unit = min(self.width / cols, self.height / rows)
        for index, rectangle in enumerate(self.rectangles):
            if index < len(self.cells):
                r, c = self.cells[index]
                rectangle.pos = (self.x + (c - 1) * unit, self.top - r * unit)
                rectangle.size = (max(0, unit - dp(2)), max(0, unit - dp(2)))
            else:
                rectangle.size = (0, 0)
