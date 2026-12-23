"""The real drop method must retain assignment hints on the drag path too."""

import ast
from pathlib import Path
from types import SimpleNamespace
from nte_gear_optimizer_app import console_plans as C
from test_console_plans import item


def test_actual_successful_drop_displays_foreign_assignment_without_blocking():
    tree = ast.parse(
        (
            Path(__file__).parents[1] / 'src/nte_gear_optimizer_app/console_menu.py'
        ).read_text(encoding='utf-8')
    )
    cls = next(
        n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'ConsoleMenu'
    )
    node = next(
        n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == 'drop'
    )
    ns = {'C': C}
    exec(
        compile(
            ast.Module(body=[node], type_ignores=[]), 'actual_console_drop', 'exec'
        ),
        ns,
    )
    plan = C.new_plan('AKANE')
    record = item()
    app = SimpleNamespace(
        debug=SimpleNamespace(
            performance=SimpleNamespace(
                start=lambda _: None, finish=lambda *a, **k: None
            )
        )
    )
    obj = SimpleNamespace(
        app=app,
        plan=plan,
        record=lambda _: record,
        notice='',
        selected=record['id'],
        save=lambda: None,
        refresh=lambda: None,
        emit=lambda *a, **k: None,
        assignment_notice=lambda _: (
            'Bei anderem Charakter ausgerüstet – Setzen bleibt möglich'
        ),
    )
    ns['drop'](obj, record['id'], 2, 1)
    assert C.placement(plan, record['id']) is not None
    assert 'anderem Charakter' in obj.notice


def test_assignment_aliases_unknowns_and_archived_never_block():
    from nte_gear_optimizer_app.inventory_draft import fact

    record = {
        'id': 'assignment',
        'record_type': 'ASSIGNMENT',
        'relationship': 'EQUIPPED',
        'item_id': 'piece',
        'character_id': fact('CHAR_AKANE_RIN'),
    }
    assert C.assignment_notice(C.new_plan('AKANE'), [record], set(), 'piece') == ''
    record['character_id'] = fact('AKANE')
    assert (
        C.assignment_notice(C.new_plan('CHAR_AKANE_RIN'), [record], set(), 'piece')
        == ''
    )
    record['character_id'] = fact('ADLER')
    assert 'anderem Charakter' in C.assignment_notice(
        C.new_plan('AKANE'), [record], set(), 'piece'
    )
    assert (
        C.assignment_notice(C.new_plan('AKANE'), [record], {'assignment'}, 'piece')
        == ''
    )
    assert 'unbekannt' in C.assignment_notice(C.new_plan(), [record], set(), 'piece')
    record['character_id'] = fact()
    assert 'unbekannt' in C.assignment_notice(
        C.new_plan('AKANE'), [record], set(), 'piece'
    )
