from types import SimpleNamespace
from nte_gear_optimizer_app.draw_probe import DrawProbe
from nte_gear_optimizer_app.canvas_variants import intersects


class Widget:
    def __init__(self, uid, rect, texture=None):
        self.uid, self.rect, self.texture = uid, rect, texture

    def walk(self):
        return iter([self])


def test_read_only_probe_distinguishes_new_visibility_from_gl_name_change():
    a = Widget(1, (0, 0, 10, 10), SimpleNamespace(id=0))
    b = Widget(2, (0, 30, 10, 40), SimpleNamespace(id=5))
    body = SimpleNamespace(children=[a, b], walk=lambda: [a, b])
    scroll = Widget(3, (0, 0, 10, 20))
    p = DrawProbe()
    p.prepare(body)

    def rect(w):
        return w.rect

    p.before(scroll, rect, intersects)
    a.texture.id = 7  # Model the actual GL allocator, not a call by the probe.
    r = p.after()
    assert r['first_visible_cards'] == [1]
    assert r['gl_name_changes_during_draw'] == [{'uid': 1, 'before': 0, 'after': 7}]
    p.before(scroll, rect, intersects)
    r = p.after()
    assert r['texture_changes'] == r['first_visible_cards'] == []
    b.rect = (0, 10, 10, 20)
    p.before(scroll, rect, intersects)
    r = p.after()
    assert r['first_visible_cards'] == r['entering_cards'] == [2]
    assert not r['gl_name_changes_during_draw']


def test_replaced_texture_is_not_misreported_as_an_upload():
    w = Widget(1, (0, 0, 10, 10), SimpleNamespace(id=1))
    p = DrawProbe()
    p.prepare(SimpleNamespace(children=[w], walk=lambda: [w]))
    p.before(w, lambda w: w.rect, intersects)
    w.texture = SimpleNamespace(id=2)
    assert not p.after()['gl_name_changes_during_draw']
