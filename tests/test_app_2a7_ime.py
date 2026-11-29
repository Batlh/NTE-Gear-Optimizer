from pathlib import Path
import importlib.util
import json
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]


def test_hook_pinned_source_and_repeat_build_without_semantic_edit():
    spec = importlib.util.spec_from_file_location(
        'hook', ROOT / 'tools/android_ime_hook.py'
    )
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)
    import pytest

    with pytest.raises(RuntimeError):
        hook.observed_source(b'arbitrary source')
    java = (
        ROOT / 'android/java/io/github/batlh/nte_gear_optimizer/NteImeConnection.java'
    ).read_text(encoding='utf-8')
    for operation in (
        'commitText',
        'setComposingText',
        'finishComposingText',
        'deleteSurroundingText',
        'deleteSurroundingTextInCodePoints',
        'setSelection',
        'setComposingRegion',
        'sendKeyEvent',
    ):
        assert '@Override public boolean ' + operation in java
        assert 'super.' + operation in java
    assert 'field.get(editor)' in java
    assert 'Thread.sleep' not in java


def test_sdl_arguments_preserved_including_edit_start_length():
    from nte_gear_optimizer_app.ime_trace import ImeTrace

    calls = []
    window = SimpleNamespace(bind=lambda **kw: None)
    trace = ImeTrace(window, lambda event, **kw: calls.append((event, kw)))
    trace.sdl('textedit', ['.', 2, 1])
    assert calls[-1][1]['args'] == ['.', 2, 1]
    assert calls[-1][1]['monotonic_ns'] > 0


def test_native_journal_keeps_real_composition_bounds_and_loss_count():
    from nte_gear_optimizer_app.ime_trace import ImeTrace

    calls = []
    row = {
        'operation': 'setComposingText',
        'before': {'composingStart': -1},
        'after': {'composingStart': 1, 'composingEnd': 2},
        'sequence': 1,
    }
    trace = ImeTrace(
        SimpleNamespace(bind=lambda **kw: None),
        lambda event, **kw: calls.append((event, kw)),
    )
    trace.native = SimpleNamespace(
        drain=lambda: json.dumps({'events': [row], 'dropped': 1})
    )
    trace.drain()
    assert calls[0] == ('android_input_connection', row)
    assert calls[1][0] == 'android_input_trace_dropped'


def test_hook_selects_app_source_and_leaves_jni_template(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location(
        'path_hook', ROOT / 'tools/android_ime_hook.py'
    )
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)
    app = tmp_path / 'src/main/java/org/libsdl/app/SDLActivity.java'
    template = (
        tmp_path
        / 'jni/SDL/android-project/app/src/main/java/org/libsdl/app/SDLActivity.java'
    )
    for p in (app, template):
        p.parent.mkdir(parents=True)
        p.write_text('original', encoding='utf-8', newline='\n')
    monkeypatch.setattr(hook, 'observed_source', lambda source: source + b' observed')
    hook.before_apk_assemble(SimpleNamespace(_dist=SimpleNamespace(dist_dir=tmp_path)))
    assert app.read_text(encoding='utf-8') == 'original observed'
    assert template.read_text(encoding='utf-8') == 'original'


def test_native_poll_patch_preserves_real_sdl_edit_bounds():
    patch = (ROOT / 'build_recipes/kivy/nte-ime-observer.patch').read_text(
        encoding='utf-8'
    )
    assert '+++ b/kivy/core/window/_window_sdl2.pyx' in patch
    assert (
        "+            return ('textedit', s, event.edit.start, event.edit.length)"
        in patch
    )
    java = (
        ROOT / 'android/java/io/github/batlh/nte_gear_optimizer/NteImeConnection.java'
    ).read_text(encoding='utf-8')
    for name in (
        'performEditorAction',
        'closeConnection',
        'getTextBeforeCursor',
        'getTextAfterCursor',
        'getSelectedText',
    ):
        assert 'super.' + name in java
        assert 'record("' + name + '"' in java
    assert 'System.identityHashCode(this)' in java
