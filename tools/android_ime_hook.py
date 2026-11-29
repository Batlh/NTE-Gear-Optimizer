"""Pinned, app-local observing wrapper; does not change SDL edit semantics."""

from pathlib import Path
import hashlib

# SDL 2.30.11 plus the pinned p4a SDLActivity.java.patch (six exact hunks).
# p4a 9562d1b4f306d0af1e76991c711114010dea4152, patch blob
# 434be4e8ba94d5aa0759b2b2df9fd69823806de7. See builder source-chain proof.
SDL_SHA = '254aae4c8262232e5ff05a2d37b8b369cee7d3fdf473a3d8d5e737149b3f89c6'
OLD = 'ic = new SDLInputConnection(this, true);'
NEW = 'ic = new io.github.batlh.nte_gear_optimizer.NteImeConnection(new SDLInputConnection(this, true));'


def observed_source(source):
    if hashlib.sha256(source).hexdigest() == SDL_SHA:
        text = source.decode('utf-8')
        assert text.count(OLD) == 1
        return text.replace(OLD, NEW).encode('utf-8')
    # A repeated build of the same dist is allowed only for this exact edit.
    text = source.decode('utf-8')
    if text.count(NEW) == 1:
        restored = text.replace(NEW, OLD).encode('utf-8')
        assert hashlib.sha256(restored).hexdigest() == SDL_SHA
        return source
    raise RuntimeError(
        'Pinned p4a SDLActivity.java differs; expected='
        + SDL_SHA
        + ' actual='
        + hashlib.sha256(source).hexdigest()
    )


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
