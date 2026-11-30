from types import SimpleNamespace

from nte_gear_optimizer_app.variant_graphics import ScrollGraphics


def adapter(scroll, window):
    registered = []
    runtime = SimpleNamespace(window=window, register_modal=registered.append)
    value = object.__new__(ScrollGraphics)
    value.scroll_ref = lambda: scroll
    value.runtime_ref = lambda: runtime
    return value, registered


class SelfParentWindow:
    def __init__(self):
        self.reads = 0

    @property
    def parent(self):
        self.reads += 1
        assert self.reads < 4, 'Window self-parent must terminate modal traversal'
        return self


def test_real_window_self_parent_contract_terminates_without_a_modal():
    window = SelfParentWindow()
    value, registered = adapter(SimpleNamespace(parent=window), window)
    value.modal()
    assert registered == [] and window.reads == 0


def test_nested_modal_is_registered_before_reaching_window():
    class ModalView:
        def __init__(self, parent):
            self.parent = parent

    window = SelfParentWindow()
    modal = ModalView(window)
    value, registered = adapter(
        SimpleNamespace(parent=SimpleNamespace(parent=modal)), window
    )
    value.modal()
    assert registered == [modal] and window.reads == 0


def test_unknown_self_parent_cycle_is_bounded_even_when_not_the_known_window():
    cycle = SelfParentWindow()
    value, registered = adapter(SimpleNamespace(parent=cycle), object())
    value.modal()
    assert registered == [] and cycle.reads == 1


def test_detached_or_gone_scroll_does_not_register_any_modal():
    for scroll in [SimpleNamespace(parent=None), None]:
        value, registered = adapter(scroll, object())
        value.modal()
        assert registered == []
