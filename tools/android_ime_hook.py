"""Pinned native editor context; Kivy remains the visible UI."""

from pathlib import Path
import hashlib

# SDL 2.30.11 plus the pinned p4a SDLActivity.java.patch (six exact hunks).
# p4a 9562d1b4f306d0af1e76991c711114010dea4152, patch blob
# 434be4e8ba94d5aa0759b2b2df9fd69823806de7. See builder source-chain proof.
SDL_SHA = '254aae4c8262232e5ff05a2d37b8b369cee7d3fdf473a3d8d5e737149b3f89c6'
OLD = 'ic = new SDLInputConnection(this, true);'
NEW = 'ic = new io.github.batlh.nte_gear_optimizer.NteImeConnection(super.onCreateInputConnection(outAttrs));'
TRANSFORMS = (
    (
        'class DummyEdit extends View implements View.OnKeyListener {',
        'class DummyEdit extends io.github.batlh.nte_gear_optimizer.NteNativeEditor implements View.OnKeyListener {',
    ),
    (
        'return SDLActivity.handleKeyEvent(v, keyCode, event, ic);',
        'return false; // Native EditText owns physical editing keys.',
    ),
    (OLD, NEW),
    (
        'outAttrs.imeOptions = EditorInfo.IME_FLAG_NO_EXTRACT_UI |',
        'outAttrs.imeOptions = EditorInfo.IME_ACTION_DONE | EditorInfo.IME_FLAG_NO_EXTRACT_UI |',
    ),
)


def observed_source(source):
    text = source.decode('utf-8')
    if hashlib.sha256(source).hexdigest() != SDL_SHA:
        # The previous observation-only dist may remain in the pinned cache.
        legacy = 'ic = new io.github.batlh.nte_gear_optimizer.NteImeConnection(new SDLInputConnection(this, true));'
        if text.count(legacy) == 1:
            text = text.replace(legacy, OLD)
        else:
            # Repeated builds must reverse to precisely the pinned source.
            for old, new in TRANSFORMS:
                if text.count(new) != 1:
                    raise RuntimeError(
                        'Unexpected SDL editor source; no permissive fallback'
                    )
                text = text.replace(new, old)
        if hashlib.sha256(text.encode('utf-8')).hexdigest() != SDL_SHA:
            raise RuntimeError('SDL source differs from complete pinned hash')
    for old, new in TRANSFORMS:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return text.encode('utf-8')


def before_apk_assemble(toolchain):
    dist = Path(toolchain._dist.dist_dir)
    # The JNI tree also contains SDL's untouched Android-project template.
    # Only this exact Gradle app source is compiled into the application.
    path = dist / 'src/main/java/org/libsdl/app/SDLActivity.java'
    if not path.is_file():
        raise RuntimeError('Pinned Gradle app SDLActivity.java is missing')
    output = observed_source(path.read_bytes())
    with path.open('w', encoding='utf-8', newline='\n') as stream:
        stream.write(output.decode('utf-8'))
