"""Reporting survives the short event ring; no Kivy window needed."""

import ast, json
from pathlib import Path
from nte_gear_optimizer_app.debug_journal import DebugJournal, JSON_MARKER
from nte_gear_optimizer_app.import_control import ImportControl


def test_selector_summary_outlives300_events(tmp_path):
    journal = DebugJournal(tmp_path)
    journal.emit('selector_rows_ready', selector='Module', duration_ms=42, count=2000)
    for i in range(310):
        journal.emit('fixture', index=i)
    text = journal.report({}, {}, full=False)
    value = json.loads(text.split(JSON_MARKER)[1])
    assert len(value['events']) == 300
    assert value['selector_summary']['by_selector']['Module']['last_ms'] == 42
    assert 'Auswahlzeiten' in text.split(JSON_MARKER)[0]


def test_unknown_total_shows_reading_not_zero():
    source = Path(__file__).parents[1] / 'src/nte_gear_optimizer_app/import_ui.py'
    node = next(
        n
        for n in ast.parse(source.read_text(encoding='utf-8')).body
        if isinstance(n, ast.FunctionDef) and n.name == 'progress_text'
    )
    scope = {}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), 'exec'), scope)
    assert scope['progress_text'](ImportControl().snapshot()) == 'Lese Datei …'
