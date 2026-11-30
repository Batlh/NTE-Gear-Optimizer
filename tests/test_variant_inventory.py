from types import SimpleNamespace

from test_variant_runtime import runtime


def test_variant_change_invalidates_inventory_after_graphics_change():
    value, _, _, _, _ = runtime()
    sequence = []
    value.app.vm = SimpleNamespace(step=1)
    value.window.children = []
    value.profiler.queue_inventory = lambda root, page: sequence.append(
        ('sample', root, page)
    )
    value.apply_graphics = lambda flags: sequence.append(('graphics', dict(flags)))
    value.settings.request('flat_surfaces', True)
    assert sequence[0][0] == 'graphics'
    assert sequence[1:] == [('sample', value.app.root_box, 2)]
    value.stop()


def test_modal_open_and_dismiss_sample_actual_top_root_not_previous_page():
    class ModalView:
        overlay_color = (0, 0, 0, 0.7)
        _is_open = False

        def bind(self, **callbacks):
            self.callbacks = callbacks

    value, _, _, _, _ = runtime()
    value.app.vm = SimpleNamespace(step=0)
    popup = ModalView()
    value.window.children = [popup, value.app.root_box]
    value.app.active_debug = (popup, {})
    value.app.active_selector = None
    queued = []
    value.profiler.queue_inventory = lambda root, page: queued.append((root, page))
    value.modal_flags = lambda *a: None
    value.update_root_visibility = lambda *a: None
    value.register_modal(popup)
    popup._is_open = True
    popup.callbacks['on_open']()
    assert queued[-1][0] is popup
    popup._is_open = False
    popup.callbacks['on_dismiss']()
    assert queued[-1] == (value.app.root_box, 1)
    value.stop()
