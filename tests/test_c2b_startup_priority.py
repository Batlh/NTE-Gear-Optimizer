"""Run actual on_start with event-loop boundaries, without loading Kivy/GL."""

import ast, os, sys, types
from pathlib import Path
from types import SimpleNamespace


def setup(monkeypatch, refs=True):
    util = types.ModuleType('kivy.utils')
    util.platform = 'win'
    monkeypatch.setitem(sys.modules, 'kivy.utils', util)
    monkeypatch.delenv('NTE_TEST_MODE', raising=False)
    source = Path(__file__).parents[1] / 'src/nte_gear_optimizer_app/app.py'
    node = next(
        n
        for c in ast.parse(source.read_text(encoding='utf-8')).body
        if isinstance(c, ast.ClassDef) and c.name == 'ComparisonApp'
        for n in c.body
        if isinstance(n, ast.FunctionDef) and n.name == 'on_start'
    )
    bindings = {}
    scheduled = []
    calls = []
    window = SimpleNamespace(
        bind=lambda **kw: bindings.update(kw),
        unbind=lambda **kw: [bindings.pop(k, None) for k in kw],
    )
    clock = SimpleNamespace(schedule_once=lambda cb, dt: scheduled.append(cb))
    state = {'inventory_refs': {'x': {'id': 'synthetic'}}} if refs else {}
    app = SimpleNamespace(
        persistence=SimpleNamespace(store=SimpleNamespace(current=state)),
        inventory_menu=SimpleNamespace(
            store=None, loading=False, ensure=lambda cb: calls.append(cb)
        ),
        settings_menu=SimpleNamespace(refresh_integrity_notice=lambda: None),
    )
    scope = {'Window': window, 'Clock': clock, 'os': os}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), 'exec'), scope)
    scope['on_start'](app)
    return app, bindings, scheduled, calls


def test_reference_load_begins_after_actual_first_frame_and_next_ui_turn(monkeypatch):
    app, bindings, scheduled, calls = setup(monkeypatch)
    assert not calls and not scheduled and 'on_flip' in bindings
    bindings['on_flip']()
    assert not bindings and not calls and len(scheduled) == 1
    scheduled.pop()(0)
    assert calls == [app.settings_menu.refresh_integrity_notice]
    assert app.persistence.store.current['inventory_refs']['x']['id'] == 'synthetic'


def test_no_refs_does_not_schedule_inventory(monkeypatch):
    _, bindings, scheduled, calls = setup(monkeypatch, False)
    assert not bindings and not scheduled and not calls


def test_user_opened_inventory_before_scheduled_load_is_not_started_twice(monkeypatch):
    app, bindings, scheduled, calls = setup(monkeypatch)
    bindings['on_flip']()
    app.inventory_menu.loading = True
    scheduled.pop()(0)
    assert not calls


def test_manual_inventory_callback_also_finishes_reference_indicator(monkeypatch):
    import time
    import sys
    from types import ModuleType

    clock_module = ModuleType('kivy.clock')
    clock_module.Clock = SimpleNamespace(
        schedule_once=lambda callback, delay: SimpleNamespace(cancel=lambda: None)
    )
    monkeypatch.setitem(sys.modules, 'kivy.clock', clock_module)

    source = Path(__file__).parents[1] / 'src/nte_gear_optimizer_app/inventory_menu.py'
    node = next(
        n
        for n in ast.parse(source.read_text(encoding='utf-8')).body
        if isinstance(n, ast.ClassDef) and n.name == 'InventoryMenu'
    )
    events = []

    class Store:
        def __init__(self, *args, **kwargs):
            self.records = []
            self.notices = []

        def load(self):
            return self

    from nte_gear_optimizer_app.game_names import selected_language
    from nte_gear_optimizer_app.inventory_cards import CardIndex

    scope = {
        'InventoryStore': Store,
        'perf_counter': time.perf_counter,
        'selected_language': selected_language,
    }
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), 'exec'), scope)
    cls = scope['InventoryMenu']
    menu = cls.__new__(cls)
    menu.store = None
    menu.loading = False
    menu.card_index = CardIndex()
    settings = SimpleNamespace(
        refresh_integrity_notice=lambda: events.append('reference_notice'),
        messages=[],
        notice=lambda *a: None,
    )
    persistence = SimpleNamespace(
        store=SimpleNamespace(records=[], app_version='test'),
        emit=lambda *a, **kw: None,
        submit=lambda worker, done: done(worker()),
    )
    menu.app = SimpleNamespace(
        settings_menu=settings,
        persistence=persistence,
        user_data_dir='unused_fake',
        vm=SimpleNamespace(catalog={}),
    )
    menu.ensure(lambda: events.append('manual_inventory'))
    assert events == ['reference_notice', 'manual_inventory']
