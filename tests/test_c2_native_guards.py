"""Native drivers are CI-only and cannot control the user's local desktop."""

from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]


def test_native_inventory_drivers_have_early_ci_guard():
    for name in ['c2_inventory_android.py', 'c2_inventory_windows.py']:
        tree = ast.parse((ROOT / 'tools' / name).read_text(encoding='utf-8'))
        first_assert = next(n for n in tree.body if isinstance(n, ast.Assert))
        assert 'GITHUB_ACTIONS' in ast.unparse(first_assert)
        assert first_assert.lineno < 20


def test_inventory_restart_cases_do_not_reset_private_state():
    for name in ['c2_inventory_android.py', 'c2_inventory_windows.py']:
        text = (ROOT / 'tools' / name).read_text(encoding='utf-8')
        assert 'pm clear' not in text and 'preserve_fixture_state' not in text
        assert '.unlink(' not in text and 'shutil.rmtree' not in text
        assert 'TOTALS_UNCHANGED' in text


def test_2000_rows_are_exercised_through_real_import_dialogs():
    for name in ['c2_inventory_android.py', 'c2_inventory_windows.py']:
        text = (ROOT / 'tools' / name).read_text(encoding='utf-8')
        assert 'range(2000)' in text
        assert 'Inventar importieren' in text
        assert 'KIVY' not in text or 'GITHUB_ACTIONS' in text
        assert 'getenv' not in text or 'SECRET' not in text
