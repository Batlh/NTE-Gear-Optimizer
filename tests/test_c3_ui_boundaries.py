"""Actual scheduling/version functions isolated from local Window creation."""

import ast
from pathlib import Path
from types import SimpleNamespace
from nte_gear_optimizer_app.import_control import ImportControl, ImportCancelled

ROOT = Path(__file__).parents[1] / 'src/nte_gear_optimizer_app'


def load_function(file, name, scope, cls=None):
    nodes = ast.parse((ROOT / file).read_text(encoding='utf-8')).body
    if cls:
        nodes = next(
            n for n in nodes if isinstance(n, ast.ClassDef) and n.name == cls
        ).body
    node = next(n for n in nodes if isinstance(n, ast.FunctionDef) and n.name == name)
    exec(
        compile(ast.Module(body=[node], type_ignores=[]), str(ROOT / file), 'exec'),
        scope,
    )
    return scope[name]


def test_selector_population_waits_for_real_flip_then_ui_turn():
    bindings, callbacks, dismiss = {}, [], {}

    class Event:
        cancelled = False

        def cancel(self):
            self.cancelled = True

    def once(callback, delay):
        event = Event()
        callbacks.append((callback, event))
        return event

    window = SimpleNamespace(
        bind=lambda **kw: bindings.update(kw),
        unbind=lambda **kw: [bindings.pop(k, None) for k in kw],
    )
    fn = load_function(
        'selector_shell.py',
        'after_first_flip',
        dict(Window=window, Clock=SimpleNamespace(schedule_once=once)),
    )
    calls = []
    fn(
        SimpleNamespace(bind=lambda **kw: dismiss.update(kw)),
        lambda: calls.append('rows'),
    )
    assert not calls and not callbacks
    bindings['on_flip']()
    assert not calls and len(callbacks) == 1
    callbacks[0][0](0)
    assert calls == ['rows']


def test_close_after_shell_frame_cancels_pending_population():
    bindings, handlers, events = {}, {}, []
    event = SimpleNamespace(cancelled=False)
    event.cancel = lambda: setattr(event, 'cancelled', True)

    def once(cb, delay):
        events.append(cb)
        return event

    fn = load_function(
        'selector_shell.py',
        'after_first_flip',
        dict(
            Window=SimpleNamespace(
                bind=lambda **kw: bindings.update(kw),
                unbind=lambda **kw: [bindings.pop(k, None) for k in kw],
            ),
            Clock=SimpleNamespace(schedule_once=once),
        ),
    )
    fn(SimpleNamespace(bind=lambda **kw: handlers.update(kw)), lambda: None)
    bindings['on_flip']()
    handlers['on_dismiss']()
    assert event.cancelled


def test_debug_device_reads_bundled_version_instead_of_old_phase():
    fn = load_function(
        'debug_control.py',
        'device',
        dict(
            platform='win',
            Window=SimpleNamespace(size=(800, 600)),
            Metrics=SimpleNamespace(density=1),
            Clock=SimpleNamespace(_max_fps=120),
        ),
        cls='DebugControl',
    )
    metadata = {'app_version': '0.29.0 Phase 2C-3 (Test)', 'commit': 'actual-build'}
    result = fn(SimpleNamespace(metadata=metadata))
    assert (
        result['app_version'] == metadata['app_version']
        and result['commit'] == 'actual-build'
    )


def test_visible_progress_dialog_cancel_wins_before_worker_delivery():
    scheduled, pending, emitted, notices, delivered = [], [], [], [], []
    tick = SimpleNamespace(cancelled=False)
    tick.cancel = lambda: setattr(tick, 'cancelled', True)

    def interval(fn, delay):
        scheduled.append(fn)
        return tick

    app = SimpleNamespace(active_debug=None)
    title = SimpleNamespace(text='')
    popup = SimpleNamespace(
        children=[SimpleNamespace(children=[title])], dismiss=lambda **kw: None
    )
    button = SimpleNamespace(disabled=False)

    def show(text, actions):
        title.text = text
        app.active_debug = (popup, {'Abbrechen': button})
        return popup

    settings = SimpleNamespace(
        app=app,
        popup=show,
        notice=notices.append,
        p=SimpleNamespace(
            submit=lambda worker, done: pending.append((worker, done)),
            emit=lambda *a, **kw: emitted.append(kw),
        ),
    )
    fn = load_function(
        'import_ui.py',
        'begin_import',
        dict(
            Clock=SimpleNamespace(schedule_interval=interval),
            ImportControl=ImportControl,
            ImportCancelled=ImportCancelled,
        ),
    )
    control = fn(
        settings, lambda control: 'checked-plan', delivered.append, kind='test'
    )
    control.progress(1234, 2000)
    scheduled[0](0)
    assert title.text == 'Prüfe 1.234 / 2.000'
    worker, done = pending[0]
    outcome = worker()
    assert control.cancel()
    done(outcome)
    assert not delivered and tick.cancelled and emitted[-1]['result'] == 'cancelled'


def test_comparison_completion_keeps_its_own_control(monkeypatch):
    import sys, types

    pending, emitted = [], []
    module = types.ModuleType('nte_gear_optimizer_app.import_ui')

    def begin(settings, action, done, **kw):
        n = len(pending) + 1
        control = SimpleNamespace(snapshot=lambda: dict(duration_ms=n))
        settings.import_control = control
        pending.append(done)
        return control

    module.begin_import = begin
    monkeypatch.setitem(sys.modules, 'nte_gear_optimizer_app.import_ui', module)
    fn = load_function(
        'settings_menu.py',
        'import_payload',
        {'__package__': 'nte_gear_optimizer_app'},
        cls='SettingsMenu',
    )
    settings = SimpleNamespace(
        p=SimpleNamespace(store=None, emit=lambda *a, **kw: emitted.append(kw)),
        notice=lambda *a: None,
        show_messages=lambda *a, **kw: None,
    )
    fn(settings, b'first')
    fn(settings, b'second')
    pending[0]({'summary': [], 'notices': []})
    assert emitted[-1]['duration_ms'] == 1


def test_inventory_worker_captures_conflict_choices(monkeypatch):
    import sys, types

    pending = []
    module = types.ModuleType('nte_gear_optimizer_app.import_ui')

    def begin(settings, action, done, **kw):
        pending.append((action, kw['control']))

    module.begin_import = begin
    monkeypatch.setitem(sys.modules, 'nte_gear_optimizer_app.import_ui', module)
    fn = load_function(
        'inventory_menu.py',
        'commit_import',
        {'__package__': 'nte_gear_optimizer_app'},
        cls='InventoryMenu',
    )
    calls = []
    menu = SimpleNamespace(
        import_plan={'id': 'first'},
        import_choices={'piece': 'copy'},
        import_control=object(),
        settings=object(),
        store=SimpleNamespace(
            apply_import=lambda plan, choices, **kw: calls.append((plan, choices))
        ),
    )
    fn(menu)
    menu.import_choices = {'piece': 'replace'}
    pending[0][0](pending[0][1])
    assert calls[0][1] == {'piece': 'copy'}
