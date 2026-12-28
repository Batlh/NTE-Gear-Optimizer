"""The actual web pack list must close over pure-Python app dependencies."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_web_python_bundle_includes_transitive_app_dependencies():
    tree = ast.parse((ROOT / 'tools/build_web.py').read_text(encoding='utf-8'))
    packs = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Tuple)
        and any(
            isinstance(v, ast.Constant) and v.value == 'viewmodel.py' for v in node.elts
        )
    ]
    assert len(packs) == 1
    packed = {v.value for v in packs[0].elts}
    app = ROOT / 'src/nte_gear_optimizer_app'
    missing = []
    for filename in sorted(packed):
        source = ast.parse((app / filename).read_text(encoding='utf-8'))
        for node in ast.walk(source):
            if isinstance(node, ast.ImportFrom):
                if node.level == 1 and node.module:
                    dependency = node.module.split('.')[0] + '.py'
                elif node.level == 0 and (node.module or '').startswith(
                    'nte_gear_optimizer_app.'
                ):
                    dependency = node.module.split('.')[1] + '.py'
                else:
                    continue
                if (app / dependency).is_file() and dependency not in packed:
                    missing.append((filename, dependency))
    assert not missing, missing
