"""Scheduler + real worker tests, no Kivy, native UI, or user directories."""

from nte_gear_optimizer_app.persistence import PersistenceController
from nte_gear_optimizer_app.viewmodel import ComparisonViewModel
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog
from nte_gear_optimizer_app.back_navigation import ExitConfirmation
from types import SimpleNamespace
import ast
from pathlib import Path


class Clock:
    def __init__(self):
        self.events = []

    def schedule_once(self, callback, delay):
        event = SimpleNamespace(callback=callback, delay=delay, canceled=False)
        event.cancel = lambda: setattr(event, 'canceled', True)
        self.events.append(event)
        return event

    def tick(self):
        events, self.events = self.events, []
        for event in events:
            if not event.canceled:
                event.callback(0)


def test_autosave_waits_for_gesture_coalesces_and_restores_step(tmp_path):
    vm = ComparisonViewModel(load_extended_catalog())
    clock = Clock()
    busy = [True]
    notices = []
    c = PersistenceController(
        tmp_path,
        vm,
        'test',
        clock,
        lambda: busy[0],
        lambda *a, **k: None,
        notices.append,
    )
    vm.current['UniversalPP'] = '1,5'
    c.completed_change()
    vm.current['UniversalPP'] = '2,5'
    vm.step = 2
    c.completed_change()
    clock.tick()
    assert not c.store.path.exists() and c.pending is not None
    busy[0] = False
    clock.tick()
    c.flush()
    assert c.store.current['state']['current']['UniversalPP'] == '2.5'
    c.stop()
    restored = ComparisonViewModel(vm.catalog)
    d = PersistenceController(
        tmp_path,
        restored,
        'test',
        clock,
        lambda: False,
        lambda *a, **k: None,
        notices.append,
    )
    assert restored.current['UniversalPP'] == '2.5' and restored.step == 2
    assert restored.last_result is None
    d.stop()


def test_partial_restore_starts_step_one_with_notice(tmp_path):
    from nte_gear_optimizer_app import comparison_storage as S

    vm = ComparisonViewModel(load_extended_catalog())
    clock = Clock()
    r = S.make_record(vm, 'auto', S.data_stamp(vm.catalog))
    r['state']['character_id'] = 'BAD'
    path = tmp_path / 'comparisons.json'
    path.write_bytes(
        S.canonical(S.envelope([], S.data_stamp(vm.catalog), 'test', current=S.seal(r)))
    )
    c = PersistenceController(
        tmp_path, vm, 'test', clock, lambda: False, lambda *a, **k: None, lambda _: None
    )
    assert vm.step == 0 and c.status()
    c.stop()


def test_back_window_once_twice_and_expired():
    now = [0.0]
    back = ExitConfirmation(lambda: now[0])
    assert back.press() == 'NOTICE'
    now[0] = 1.99
    assert back.press() == 'EXIT'
    assert back.press() == 'NOTICE'
    now[0] = 4
    assert back.press() == 'NOTICE'
    now[0] = 6
    assert back.press() == 'NOTICE'
    now[0] = 6.1
    assert back.press() == 'EXIT'


def test_real_selection_flush_mutate_render_save_order():
    root = Path(__file__).resolve().parents[1]
    tree = ast.parse(
        (root / 'src/nte_gear_optimizer_app/app.py').read_text(encoding='utf-8')
    )
    cls = next(
        n
        for n in tree.body
        if isinstance(n, ast.ClassDef) and n.name == 'ComparisonApp'
    )
    for name in ('change', 'profile_change'):
        method = next(
            n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == name
        )
        events = []
        fake = SimpleNamespace(
            dismiss_keyboard=lambda: events.append('flush'),
            vm=SimpleNamespace(set_override=lambda *a: events.append('mutate')),
            render=lambda: events.append('render'),
            persist_completed_change=lambda: events.append('save'),
        )
        ns = {}
        exec(
            compile(ast.Module(body=[method], type_ignores=[]), '<actual>', 'exec'), ns
        )
        if name == 'change':
            ns[name](fake, lambda _: events.append('mutate'), None)
        else:
            ns[name](fake, 'ProfileType', 'DAMAGE')
        assert events == ['flush', 'mutate', 'render', 'save']


def test_settings_semantics_do_not_intercept_ordinary_touches():
    root = Path(__file__).resolve().parents[1]
    java = (
        root
        / 'android/java/io/github/batlh/nte_gear_optimizer/NteAccessibilityTarget.java'
    ).read_text(encoding='utf-8')
    assert 'setContentDescription("Einstellungen")' in java
    assert (
        'info.addAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_CLICK)' in java
    )
    assert 'dispatchTouchEvent(MotionEvent event)' in java
    block = java.split('dispatchTouchEvent(MotionEvent event)', 1)[1].split('}', 1)[0]
    assert 'return false;' in block
    assert 'action.run(); return true;' in java


def test_closed_controller_never_schedules_new_writes(tmp_path):
    vm = ComparisonViewModel(load_extended_catalog())
    clock = Clock()
    c = PersistenceController(
        tmp_path, vm, 'test', clock, lambda: False, lambda *a, **k: None, lambda _: None
    )
    c.stop()
    before = len(clock.events)
    vm.current['UniversalPP'] = '1'
    c.completed_change()
    assert len(clock.events) == before and c.pending is None


def test_many_notices_keep_status_visible_and_reasons_reachable():
    root = Path(__file__).resolve().parents[1]
    tree = ast.parse(
        (root / 'src/nte_gear_optimizer_app/settings_menu.py').read_text(
            encoding='utf-8'
        )
    )
    cls = next(
        n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'SettingsMenu'
    )
    notice = next(
        n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == 'notice'
    )
    ns = {}
    exec(
        compile(ast.Module(body=[notice], type_ignores=[]), '<actual notice>', 'exec'),
        ns,
    )
    fake = SimpleNamespace(
        messages=[],
        refresh_integrity_notice=lambda: None,
        _notice_height=lambda widget: None,  # Native geometry is a separate CI probe.
        app=SimpleNamespace(
            persistence_notice=SimpleNamespace(text=''),
            debug=SimpleNamespace(journal=SimpleNamespace(emit=lambda *a, **k: None)),
        ),
    )
    text = 'Verändert oder nicht vom Tool erzeugt\n' + '\n'.join(
        'Hinweis ' + str(i) for i in range(200)
    )
    ns['notice'](fake, text)
    assert fake.app.persistence_notice.text.startswith(
        'Verändert oder nicht vom Tool erzeugt'
    )
    assert len(fake.app.persistence_notice.text) < 700
    assert len(fake.messages) == 201


def test_actual_widget_sync_preserves_unknown_input_state():
    from types import MethodType
    from nte_gear_optimizer_app.comparison_storage import snapshot

    root = Path(__file__).resolve().parents[1]
    tree = ast.parse(
        (root / 'src/nte_gear_optimizer_app/app.py').read_text(encoding='utf-8')
    )
    cls = next(
        n
        for n in tree.body
        if isinstance(n, ast.ClassDef) and n.name == 'ComparisonApp'
    )
    names = {
        'sync_widget_text',
        'sync_input_values',
        'input_changed',
        'set_white_input',
        'set_ark_level_input',
    }
    methods = [
        n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in names
    ]
    ns = {}
    exec(
        compile(
            ast.Module(body=methods, type_ignores=[]),
            '<actual restored bindings>',
            'exec',
        ),
        ns,
    )
    vm = ComparisonViewModel(load_extended_catalog())
    vm.current = {'UniversalPP': None}
    vm.white_panel_base = None
    vm.ark_level = ''
    vm._storage_unknown_level = True
    fake = SimpleNamespace(
        vm=vm,
        inputs={},
        syncing_input_values=False,
        update_white_visibility=lambda: None,
    )
    for name in names:
        setattr(fake, name, MethodType(ns[name], fake))

    class Widget:
        def __init__(self, callback):
            self._text = '99'
            self.callback = callback

        @property
        def text(self):
            return self._text

        @text.setter
        def text(self, value):
            self._text = value
            self.callback(value)

    fake.inputs = {
        ('current', 'UniversalPP'): Widget(
            lambda v: fake.input_changed('current', 'UniversalPP', v)
        ),
        ('white', 'WhitePanelBase'): Widget(fake.set_white_input),
        ('level', 'ArkLevel'): Widget(fake.set_ark_level_input),
    }
    before = snapshot(vm)
    fake.sync_input_values()
    assert snapshot(vm) == before
    assert all(w.text == '' for w in fake.inputs.values())
    assert not fake.syncing_input_values
    fake.inputs[('current', 'UniversalPP')].text = '1'
    assert vm.current['UniversalPP'] == '1'


def test_restart_tests_do_not_reset_or_inject_app_state():
    root = Path(__file__).resolve().parents[1]
    restart = (root / 'tools/c1_storage_android.py').read_text(encoding='utf-8')
    assert 'preserve_fixture_state' not in restart
    assert 'pm clear' not in restart and 'nte_ci_storage_namespace' not in restart
    fixture = (root / 'tools/c1_fixture_state.py').read_text(encoding='utf-8')
    assert "'emulator-'" in fixture and 'ro.kernel.qemu' in fixture
    assert "'mv'" in fixture and 'assert before == after' in fixture
    assert 'unlink' not in fixture and 'rm ' not in fixture


def test_native_semantic_invocation_respects_modal_boundary():
    root = Path(__file__).resolve().parents[1]
    tree = ast.parse(
        (root / 'src/nte_gear_optimizer_app/settings_menu.py').read_text(
            encoding='utf-8'
        )
    )
    cls = next(
        n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'SettingsMenu'
    )
    method = next(
        n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == 'menu'
    )
    ns = {}
    exec(
        compile(
            ast.Module(body=[method], type_ignores=[]), '<actual modal guard>', 'exec'
        ),
        ns,
    )
    for selector, dialog in [(object(), None), (None, object())]:
        fake = SimpleNamespace(
            app=SimpleNamespace(active_selector=selector, active_debug=dialog)
        )
        assert ns['menu'](fake) is None


def test_native_button_routes_only_its_own_clicked_command():
    from nte_gear_optimizer_app.settings_accessibility_windows import settings_command

    assert settings_command(0x111, 0, 123, 123)
    assert not settings_command(0x111, 0, 456, 123)
    assert not settings_command(0x111, 7 << 16, 123, 123)
    assert not settings_command(0x200, 0, 123, 123)
    assert not settings_command(0x111, 0, 0, None)


def test_native_warmup_edge_keeps_unverified_and_rejects_interior():
    import pytest

    root = Path(__file__).resolve().parents[1]
    tree = ast.parse((root / 'tools/a10_warmup_android.py').read_text(encoding='utf-8'))
    method = next(
        n
        for n in tree.body
        if isinstance(n, ast.FunctionDef) and n.name == 'measured_or_proven_edge'
    )
    ns = {}
    exec(
        compile(
            ast.Module(body=[method], type_ignores=[]),
            '<actual native edge evidence>',
            'exec',
        ),
        ns,
    )
    classify = ns['measured_or_proven_edge']
    actual = {
        'status': 'UNVERIFIED_INSUFFICIENT_FRAMES',
        'drawn_frames': 1,
        'end_reason': 'PHYSICS_STOPPED_POSITION_FLIPPED',
    }
    assert classify(actual, 0, 0, 15) is False
    assert actual['status'] == 'UNVERIFIED_INSUFFICIENT_FRAMES'
    for pos, target, prior, row in [
        (0.01, 0, 15, actual),
        (0, 0, 0, actual),
        (0, 0, 15, dict(actual, drawn_frames=0)),
        (0, 0, 15, dict(actual, end_reason='UNKNOWN')),
    ]:
        with pytest.raises(AssertionError):
            classify(row, pos, target, prior)
    assert classify({'status': 'MEASURED_GL_FLIP_PROXY'}, 0.5, 0, 0) is True


def test_native_settings_returns_keyboard_to_own_host_before_modal():
    from nte_gear_optimizer_app.settings_accessibility_windows import activate_settings

    events = []

    def set_focus(hwnd):
        events.append(('focus', hwnd))

    def menu():
        events.append(('menu',))

    activate_settings({'closed': False, 'parent': 123}, set_focus, menu)
    assert events == [('focus', 123), ('menu',)]
    for bridge in [{'closed': True, 'parent': 123}, {'closed': False, 'parent': None}]:
        events.clear()
        activate_settings(bridge, set_focus, menu)
        assert events == []
