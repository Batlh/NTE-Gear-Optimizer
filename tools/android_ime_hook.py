"""Pinned, app-local observing wrapper; does not change SDL edit semantics."""

from pathlib import Path
import hashlib

SDL_SHA = '5c66bc3a716d37979400b4dbf5637d08e9c202999606d2c3e54f3abc18bbfe50'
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
    raise RuntimeError('Pinned SDLActivity.java differs; refuse speculative patch')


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
