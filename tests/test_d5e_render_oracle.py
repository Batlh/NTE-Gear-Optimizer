"""The fresh drawing oracle must normalize deferred rectangle construction."""

import ast
from pathlib import Path
from types import SimpleNamespace


def signature_function():
    root = Path(__file__).parents[1]
    tree = ast.parse(
        (root / 'ci/phase2d5e/console_full_windows.py').read_text(encoding='utf-8')
    )
    function = next(
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.FunctionDef) and n.name == 'signature'
    )
    scope = {}
    exec(
        compile(
            ast.Module(body=[function], type_ignores=[]), '<drawing-oracle>', 'exec'
        ),
        scope,
    )
    return scope['signature']


def board(points, rectangle, close):
    line = type('Line', (), {})()
    line.points, line.rectangle, line.close, line.width = points, rectangle, close, 0.6
    return SimpleNamespace(canvas=SimpleNamespace(children=[line]))


def test_fresh_rectangle_matches_its_observed_built_points():
    signature = signature_function()
    fresh = board([], (8.0, 637.444, 77.356, 77.356), False)
    built = board(
        [8.0, 637.444, 85.356, 637.444, 85.356, 714.8, 8.0, 714.8], None, True
    )
    # Before the correction this is the same empty-versus-built difference
    # observed in all1525 CI samples, not a product rendering defect.
    assert signature(fresh) == signature(built, rendered=True)


def test_wrong_or_missing_observed_geometry_is_not_accepted():
    signature = signature_function()
    fresh = board([], (8.0, 637.444, 77.356, 77.356), False)
    wrong = board(
        [9.0, 637.444, 85.356, 637.444, 85.356, 714.8, 8.0, 714.8], None, True
    )
    assert signature(fresh) != signature(wrong, rendered=True)
    missing = board([], (8.0, 637.444, 77.356, 77.356), False)
    assert signature(fresh) != signature(missing, rendered=True)
