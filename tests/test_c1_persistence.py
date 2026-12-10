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
