"""Console-only outer overflow; the board/list keep their original touch path."""

from kivy.metrics import dp
from .responsive_scroll import ResponsiveScrollView


def board_extent(width, height, reserved, minimum):
    side = min(width, max(minimum, height - reserved))
    return side, max(height, side + reserved)


class ConsoleViewport(ResponsiveScrollView):
    def __init__(self, controller, **kwargs):
        self.controller = controller
        super().__init__(
            do_scroll_x=False,
            scroll_type=['bars', 'content'],
            bar_width=dp(12),
            **kwargs,
        )
        self.route_key = 'nte.console.viewport.' + str(self.uid)

    def direct(self, name, touch):
        touch.push()
        try:
            touch.apply_transform_2d(self.to_local)
            return self._viewport.dispatch(name, touch)
        finally:
            touch.pop()

    def on_touch_down(self, touch):
        if self._viewport is None or not self.collide_point(*touch.pos):
            return super().on_touch_down(touch)
        overflow = self._viewport.height > self.height + dp(1)
        touch.push()
        try:
            touch.apply_transform_2d(self.to_local)
            interactive = any(
                w is not None and w.collide_point(*touch.pos)
                for w in (self.controller.board, self.controller.selector)
            )
        finally:
            touch.pop()
        # A visible edge scrollbar remains available even if the board fills
        # a very short window. Board/list contacts never wait for outer scroll.
        edge = overflow and touch.x >= self.right - self.bar_width
        if not edge and (not overflow or interactive):
            touch.ud[self.route_key] = True
            return self.direct('on_touch_down', touch)
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if touch.ud.get(self.route_key):
            return self.direct('on_touch_move', touch)
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        if touch.ud.get(self.route_key):
            return self.direct('on_touch_up', touch)
        return super().on_touch_up(touch)
