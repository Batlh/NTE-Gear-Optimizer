"""Run the actual resize closure without importing Kivy or opening a window."""

import ast
from pathlib import Path
from types import SimpleNamespace as NS
import pytest

ROOT = Path(__file__).parents[1] / 'src/nte_gear_optimizer_app'


def function(file, name, scope):
    tree = ast.parse((ROOT / file).read_text(encoding='utf-8'))
    node = next(
        n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name
    )
    exec(
        compile(ast.Module(body=[node], type_ignores=[]), str(ROOT / file), 'exec'),
        scope,
    )
    return scope[name]


@pytest.mark.parametrize(
    'width,height',
    [
        (900, 700),
        (700, 900),
        (1280, 720),
        (412, 860),
        (412, 500),
        (320, 640),
        (320, 200),
    ],
)
@pytest.mark.parametrize('row_extent', [100, 144, 200, 300])
def test_actual_grouped_console_preserves_full_list_row(width, height, row_extent):
    root = NS(padding=[8, 8, 8, 8], spacing=4, height=0)
    content = NS(spacing=8, orientation='vertical')
    viewport = NS(width=width * 0.98, height=height * 0.98)
    holder = NS()
    owner = NS(
        plan_button=NS(height=52),
        config_button=NS(height=60),
        footer=NS(height=48),
        board=NS(size=None),
        selector=NS(stride=row_extent + 4),
    )
    scope = {
        'root': root,
        'content': content,
        'viewport': viewport,
        'holder': holder,
        'self': owner,
        'dp': lambda v: v,
    }
    scope['board_extent'] = function('console_viewport.py', 'board_extent', {})
    function('console_menu.py', 'resize_board', scope)()
    # Independent BoxLayout accounting: four root children => three root gaps;
    # the vertical content has two children => one additional inner gap.
    fixed = 16 + 3 * 4 + 52 + 60 + 48
    content_height = root.height - fixed
    selector_height = (
        content_height
        if content.orientation == 'horizontal'
        else content_height - owner.board.size[1] - 8
    )
    assert selector_height >= row_extent - 1e-6
    assert owner.board.size[0] / 5 >= 48 - 1e-6
    assert root.height >= viewport.height
