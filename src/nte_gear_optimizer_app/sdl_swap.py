"""Read/write only the already current SDL2 GL context, on its GL thread."""

import ctypes
import threading


class SDLSwap:
    def __init__(self, platform, loader=ctypes.CDLL):
        self.platform, self.loader = platform, loader
        self.library = None
        self.failure = None
        self.thread = threading.get_ident()

    def connect(self):
        names = (
            ('libSDL2.so',)
            if self.platform == 'android'
            else (
                ('SDL2.dll',)
                if self.platform == 'win'
                else ('libSDL2-2.0.so.0', 'libSDL2.so')
            )
        )
        for name in names:
            try:
                library = self.loader(name)
                library.SDL_GL_GetCurrentContext.argtypes = []
                library.SDL_GL_GetCurrentContext.restype = ctypes.c_void_p
                library.SDL_GL_GetSwapInterval.argtypes = []
                library.SDL_GL_GetSwapInterval.restype = ctypes.c_int
                library.SDL_GL_SetSwapInterval.argtypes = [ctypes.c_int]
                library.SDL_GL_SetSwapInterval.restype = ctypes.c_int
                if not library.SDL_GL_GetCurrentContext():
                    self.failure = 'NO_CURRENT_CONTEXT_IN_LOADED_SDL'
                    continue
                self.library = library
                self.failure = None
                return True
            except (OSError, AttributeError) as error:
                self.failure = type(error).__name__
        return False

    def read(self):
        if threading.get_ident() != self.thread:
            return {'status': 'UNVERIFIED_WRONG_GL_THREAD'}
        if self.library is None and not self.connect():
            return {'status': 'UNVERIFIED_SDL_UNAVAILABLE', 'reason': self.failure}
        try:
            context = self.library.SDL_GL_GetCurrentContext()
            if not context:
                return {'status': 'UNVERIFIED_NO_CURRENT_CONTEXT'}
            return {
                'status': 'READ_CURRENT_CONTEXT',
                'context': int(context),
                'interval': int(self.library.SDL_GL_GetSwapInterval()),
                'source': 'SDL_GL_GetCurrentContext / SDL_GL_GetSwapInterval',
            }
        except (OSError, AttributeError) as error:
            return {
                'status': 'UNVERIFIED_SDL_QUERY_FAILED',
                'reason': type(error).__name__,
            }

    def set(self, interval):
        if type(interval) is not int:
            raise ValueError('Swap interval must be an integer')
        before = self.read()
        if before['status'] != 'READ_CURRENT_CONTEXT':
            return before
        try:
            result = int(self.library.SDL_GL_SetSwapInterval(interval))
        except (OSError, AttributeError) as error:
            return {
                'status': 'UNVERIFIED_SET_SWAP_FAILED',
                'reason': type(error).__name__,
            }
        after = self.read()
        if result != 0 or after.get('interval') != interval:
            return {
                'status': 'UNVERIFIED_SET_SWAP_FAILED',
                'requested': interval,
                'return_code': result,
                'after': after,
            }
        return {
            **after,
            'status': 'SET_AND_READ_CURRENT_CONTEXT',
            'requested': interval,
        }
