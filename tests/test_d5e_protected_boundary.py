"""ALT's 225 frozen files; only the explicitly pinned E03 wrapper may differ."""

import ast, hashlib, json
from pathlib import Path


def test_alt_225_protection_and_inventory_exception_are_exact():
    root = Path(__file__).parents[1]
    policy = json.loads((root / 'ci/phase2d5e/PROTECTED_BOUNDARY.json').read_bytes())
    prior = json.loads((root / 'ci/phase2d5d/PROTECTED_BOUNDARY.json').read_bytes())
    assert policy['baseline_commit'] == '84b6d3bad79b5b726c456685dd8f99772060c6eb'
    assert len(policy['paths']) == 225 and set(policy['paths']) == set(prior['paths'])
    assert set(policy['authorized_exception']) == {
        'src/nte_gear_optimizer_app/inventory_store.py'
    }
    for name in policy['paths']:
        expected = (
            policy['authorized_exception']
            .get(name, {})
            .get('sha256', policy['ALT_sha256'][name])
        )
        assert (
            hashlib.sha256((root / name).read_bytes()).hexdigest().upper() == expected
        ), name


def test_inventory_store_has_no_other_semantic_change_from_alt():
    root = Path(__file__).parents[1]
    original = (root / 'ci/phase2d5e/ALT_INVENTORY_STORE.py.txt').read_bytes()
    assert (
        hashlib.sha256(original).hexdigest().upper()
        == '7F03ABE885F60C06AB56C855C9CC98AC778F31FD628A26B3F18B3268BAFF061D'
    )
    current = ast.parse(
        (root / 'src/nte_gear_optimizer_app/inventory_store.py').read_text(
            encoding='utf-8'
        )
    )
    wrappers = []
    imports = []
    trusted_wrappers = []

    class RemoveOnlyGCContext(ast.NodeTransformer):
        def visit_ImportFrom(self, node):
            if node.module == 'contextlib' and [n.name for n in node.names] == [
                'nullcontext'
            ]:
                imports.append(node)
                return None
            return node

        def visit_If(self, node):
            if isinstance(node.test, ast.Name) and node.test.id == 'trusted_pages':
                if len(node.body) == 1 and isinstance(node.body[0], ast.With):
                    trusted_wrappers.append(node)
            return self.generic_visit(node)

        def visit_With(self, node):
            expected = ast.parse(
                "with getattr(self, 'validated_page_context', nullcontext)():\n    pass"
            ).body[0]
            if ast.dump(node.items[0].context_expr) == ast.dump(
                expected.items[0].context_expr
            ):
                assert len(node.items) == 1 and node.items[0].optional_vars is None
                wrappers.append(node)
                return self.generic_visit(node).body
            return self.generic_visit(node)

    normalized = RemoveOnlyGCContext().visit(current)
    assert len(wrappers) == len(imports) == len(trusted_wrappers) == 1
    assert ast.dump(normalized) == ast.dump(ast.parse(original))
