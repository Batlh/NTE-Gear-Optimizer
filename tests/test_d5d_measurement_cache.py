import ast
from pathlib import Path
from types import SimpleNamespace as NS
from nte_gear_optimizer_app.card_geometry_cache import DisplayMemo


def test_measurements_survive_reopening_but_not_catalog_replacement():
    source = (
        Path(__file__).parents[1]
        / 'src/nte_gear_optimizer_app/inventory_card_widgets.py'
    )
    tree = ast.parse(source.read_text(encoding='utf-8'))
    method = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == 'measurement_cache'
    )
    namespace = {'DisplayMemo': DisplayMemo}
    exec(
        compile(ast.Module(body=[method], type_ignores=[]), str(source), 'exec'),
        namespace,
    )
    get = namespace['measurement_cache']
    app = NS(vm=NS(catalog={}))
    first = get(app)
    calls = []
    assert first['height'].get(('style', 'text'), lambda: calls.append(1) or 212) == 212
    second = get(app)
    assert (
        second is first and second['height'].get(('style', 'text'), lambda: 999) == 212
    )
    assert calls == [1]
    app.vm.catalog = {}
    third = get(app)
    assert (
        third is not first
        and third['height'].get(('style', 'text'), lambda: 333) == 333
    )
    assert third['height'].limit == 4096 and third['advance'].limit == 8192
