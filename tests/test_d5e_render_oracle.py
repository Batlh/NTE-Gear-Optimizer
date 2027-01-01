"""Build the fresh reference without repairing stale observed drawing points."""

import ast
from pathlib import Path
from types import SimpleNamespace


def oracle_function(name):
    root = Path(__file__).parents[1]
    tree = ast.parse(
        (root / 'ci/phase2d5e/console_full_windows.py').read_text(encoding='utf-8')
    )
    function = next(
        n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name
    )
    scope = {}
    exec(
        compile(
            ast.Module(body=[function], type_ignores=[]), '<drawing-oracle>', 'exec'
        ),
        scope,
    )
    return scope[name]


def board(points, rectangle, close):
    line = type('Line', (), {})()
    line.points, line.rectangle, line.close, line.width = points, rectangle, close, 0.6

    def render():
        if line.rectangle:
            x, y, w, h = line.rectangle
            line.points = [x, y, x + w, y, x + w, y + h, x, y + h]
            line.close = True
        return SimpleNamespace(texture=SimpleNamespace(size=(100, 100), id=1))

    return SimpleNamespace(
        canvas=SimpleNamespace(children=[line]), export_as_image=render
    )


def test_fresh_rectangle_matches_its_observed_built_points():
    signature = oracle_function('signature')
    fresh = board([], (8.0, 637.444, 77.356, 77.356), False)
    built = board(
        [8.0, 637.444, 85.356, 637.444, 85.356, 714.8, 8.0, 714.8], None, True
    )
    # Before the correction this is the same empty-versus-built difference
    # observed in all1525 CI samples, not a product rendering defect.
    image = oracle_function('draw_reference')(fresh)
    assert image.texture.id == 1
    assert signature(fresh) == signature(built)


def test_wrong_or_missing_observed_geometry_is_not_accepted():
    signature = oracle_function('signature')
    fresh = board([], (8.0, 637.444, 77.356, 77.356), False)
    wrong = board(
        [9.0, 637.444, 85.356, 637.444, 85.356, 714.8, 8.0, 714.8], None, True
    )
    oracle_function('draw_reference')(fresh)
    assert signature(fresh) != signature(wrong)
    missing = board([], (8.0, 637.444, 77.356, 77.356), False)
    assert signature(fresh) != signature(missing)


def test_cancelled_clear_is_not_a_completed_clear():
    predicate = oracle_function('is_completed_clear')
    assert predicate('RANDOM_205501_9_CLEAR')
    assert not predicate('RANDOM_205501_14_CANCEL_CLEAR')
    assert not predicate('RANDOM_205503_17_CANCEL_CLEAR')
    assert not predicate('SAVE_FAILED_CLEAR')
