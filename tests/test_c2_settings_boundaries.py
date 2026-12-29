"""Exercise actual UI methods without starting a local UI."""

import ast
from pathlib import Path
from types import SimpleNamespace

from nte_gear_optimizer_app.header_fit import fit_font
from nte_gear_optimizer_app.data_stamps import is_current_stamp

ROOT = Path(__file__).resolve().parents[1] / 'src/nte_gear_optimizer_app'


def method(file, cls, name):
    tree = ast.parse((ROOT / file).read_text(encoding='utf-8'))
    node = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls)
    fn = next(n for n in node.body if isinstance(n, ast.FunctionDef) and n.name == name)
    ns = {
        '__name__': 'nte_gear_optimizer_app.settings_menu',
        '__package__': 'nte_gear_optimizer_app',
        'is_current_stamp': is_current_stamp,
    }
    exec(compile(ast.Module(body=[fn], type_ignores=[]), '<actual method>', 'exec'), ns)
    return ns[name]


def test_full_header_fits_at_layout_instead_of_truncation():
    for width in (100, 180, 240, 400):

        def measured(size):
            return size * 12

        font = fit_font(width, 22, measured)
        assert measured(font) <= width
        assert 1 <= font <= 22
    assert fit_font(0, 22, lambda _: 0) == 22


def test_flag_toggles_without_debug_object():
    events = []
    awake = SimpleNamespace(requested=False, request=lambda v: events.append(v))
    store = SimpleNamespace(save_settings=lambda v: events.append(('save', v)))

    def submit(action, callback):
        result = action()
        callback(result)

    menu = SimpleNamespace(
        app=SimpleNamespace(screen_awake=awake),
        p=SimpleNamespace(store=store, submit=submit),
        menu=lambda: events.append('menu'),
    )
    method('settings_menu.py', 'SettingsMenu', 'toggle_awake')(menu)
    assert events == [('save', True), True, 'menu']


def test_native_flag_owner_is_app_not_debug_lifecycle():
    source = (ROOT / 'app.py').read_text(encoding='utf-8')
    assert 'self.debug.screen_awake' not in source
    source = (ROOT / 'settings_menu.py').read_text(encoding='utf-8')
    assert 'self.app.debug.screen_awake' not in source
    assert 'self.screen_awake = app.screen_awake' in (
        ROOT / 'debug_control.py'
    ).read_text(encoding='utf-8')


def test_persistent_warning_survives_transient_exit_notice():
    from nte_gear_optimizer_app.comparison_storage import data_stamp
    from nte_gear_optimizer_app.legacy_reference import load_extended_catalog

    catalog = load_extended_catalog()
    fake = SimpleNamespace(
        _notice_height=lambda widget: None,  # Text-only adapter; geometry tested in CI.
        p=SimpleNamespace(
            store=SimpleNamespace(
                current={'modified': True, 'data_stamp': data_stamp(catalog)}
            )
        ),
        app=SimpleNamespace(
            vm=SimpleNamespace(catalog=catalog),
            integrity_notice=SimpleNamespace(text=''),
            persistence_notice=SimpleNamespace(text=''),
        ),
    )
    method('settings_menu.py', 'SettingsMenu', 'refresh_integrity_notice')(fake)
    before = fake.app.integrity_notice.text
    fake.app.persistence_notice.text = 'Nochmal drücken zum Beenden'
    assert 'verändert' in before and '⚠' in before
    assert fake.app.integrity_notice.text == before
