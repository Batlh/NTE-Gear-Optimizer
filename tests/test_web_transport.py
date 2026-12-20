"""Pure transport and static web boundaries; no local browser or UI."""

import importlib.util
import json
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def adapter():
    spec = importlib.util.spec_from_file_location(
        'web_adapter_test', ROOT / 'web/adapter.py'
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def ask(adapter, **message):
    return json.loads(adapter.dispatch(json.dumps(message)))


def test_unknown_values_do_not_become_zero(adapter):
    state = ask(adapter, op='state')
    assert state['current'] == {} and state['x'] == {} and state['y'] == {}
    assert state['result'] is None
    ask(adapter, op='calculate')
    assert adapter.vm.last_result['engine'].get('Verdict') is None


@pytest.mark.parametrize('raw', ['1,5', '1.5', '2.560', '.6', '2560.', '80.8', '80,8'])
def test_raw_inputs_use_existing_python_rules(adapter, raw):
    from nte_gear_optimizer_app.viewmodel import numeric_hint

    state = ask(adapter, op='value', group='current', field='UniversalPP', value=raw)
    assert state['current']['UniversalPP'] == raw
    assert state['hints']['current']['UniversalPP'] == numeric_hint(
        raw, group='current', field='UniversalPP'
    )


def test_shared_manual_comparison(adapter):
    for field, value in [
        ('ProfileType', 'DAMAGE'),
        ('ScalingStat', 'ANG'),
        ('CritEligible', 'FALSE'),
        ('BreakEligible', 'FALSE'),
        ('CycleType', 'NONE'),
    ]:
        ask(adapter, op='override', field=field, value=value)
    for group in ('scale', 'bonus'):
        ask(adapter, op='zero', group=group)
        ask(adapter, op='zero', group=group, parts=True)
    ask(adapter, op='value', group='current', field='ScaleDirect', value='100')
    ask(adapter, op='value', group='y', field='ScaleDirect', value='10')
    for _ in range(3):
        state = ask(adapter, op='next')
    assert state['result']['engine']['Verdict'] == 'BETTER'
    assert isinstance(state['compact'], str) and isinstance(state['details'], str)
    assert ask(adapter, op='back')['step'] == 2


def test_html_has_no_inline_script_or_style():
    from html.parser import HTMLParser

    class Check(HTMLParser):
        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            assert not any(key.startswith('on') or key == 'style' for key in attrs)
            if tag == 'script':
                assert attrs.get('src')

    Check().feed((ROOT / 'web/index.html').read_text(encoding='utf-8'))
    html = (ROOT / 'web/index.html').read_text(encoding='utf-8')
    for directive in (
        "worker-src 'self'",
        "connect-src 'self'",
        "base-uri 'none'",
        "object-src 'none'",
    ):
        assert directive in html


def test_web_sources_do_not_publish_or_use_cdn():
    for name in ('app.js', 'worker.js', 'index.html', 'app.css'):
        text = (ROOT / 'web' / name).read_text(encoding='utf-8')
        assert 'https://' not in text and 'http://' not in text
    assert 'localStorage' not in (ROOT / 'web/app.js').read_text(encoding='utf-8')


def test_static_module_imports_are_in_the_shipped_frontend():
    import ast, re

    tree = ast.parse((ROOT / 'tools/build_web.py').read_text(encoding='utf-8'))
    entries = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Tuple)
        and any(
            isinstance(v, ast.Constant) and v.value == 'index.html' for v in node.elts
        )
    )
    shipped = {v.value for v in entries.elts}
    for name in shipped:
        if not name.endswith('.js'):
            continue
        source = (ROOT / 'web' / name).read_text(encoding='utf-8')
        for dependency in re.findall(r"from ['\"]\./([^'\"]+)['\"]", source):
            assert dependency in shipped or dependency == 'runtime/pyodide.mjs', (
                name,
                dependency,
            )


def test_worker_embedded_python_parses_before_browser_execution():
    import ast, re

    code = (ROOT / 'web/worker.js').read_text(encoding='utf-8')
    blocks = re.findall(r'runPythonAsync\(`([\s\S]*?)`\)', code)
    assert blocks
    for block in blocks:
        ast.parse(block)


def test_real_sender_keeps_domain_id_separate_from_request_sequence():
    import subprocess, json

    source = (ROOT / 'web/app.js').read_text(encoding='utf-8')
    body = source[
        source.index('function send(message)') : source.index('function storageStatus')
    ]
    script = (
        "const vm=require('node:vm');const messages=[];const context={sequence:0,waiting:new Map(),worker:{postMessage:value=>messages.push(value)}};vm.createContext(context);vm.runInContext("
        + json.dumps(body)
        + ",context);context.send({op:'store_archive',id:'ITEM_UUID'});context.send({op:'store_load_named',id:'COMPARISON_UUID'});console.log(JSON.stringify({messages,keys:[...context.waiting.keys()]}));"
    )
    observed = json.loads(subprocess.check_output(['node', '-e', script], text=True))
    assert observed['messages'] == [
        {'op': 'store_archive', 'id': 'ITEM_UUID', 'request_id': 1},
        {'op': 'store_load_named', 'id': 'COMPARISON_UUID', 'request_id': 2},
    ]
    assert observed['keys'] == [1, 2]
