"""Isolated Windows CI desktop preparation; never operates on a local desktop."""

import ctypes
from ctypes import wintypes as W
import os
import sys


class Mode(ctypes.Structure):
    _fields_ = [
        ('device', W.WCHAR * 32),
        ('spec', W.WORD),
        ('driver', W.WORD),
        ('size', W.WORD),
        ('extra', W.WORD),
        ('fields', W.DWORD),
        ('x', W.LONG),
        ('y', W.LONG),
        ('orientation', W.DWORD),
        ('fixed', W.DWORD),
        ('color', W.SHORT),
        ('duplex', W.SHORT),
        ('yres', W.SHORT),
        ('tt', W.SHORT),
        ('collate', W.SHORT),
        ('form', W.WCHAR * 32),
        ('logpixels', W.WORD),
        ('bits', W.DWORD),
        ('width', W.DWORD),
        ('height', W.DWORD),
        ('flags', W.DWORD),
        ('frequency', W.DWORD),
        ('icm_method', W.DWORD),
        ('icm_intent', W.DWORD),
        ('media', W.DWORD),
        ('dither', W.DWORD),
        ('reserved1', W.DWORD),
        ('reserved2', W.DWORD),
        ('pan_width', W.DWORD),
        ('pan_height', W.DWORD),
    ]


def adequate(width, height):
    return width >= 1400 and height >= 1000


def prepare_ci_desktop():
    assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32', (
        "CI Windows only; never foreground or change the user's local desktop"
    )
    api = ctypes.windll.user32
    api.EnumDisplaySettingsW.argtypes = [W.LPCWSTR, W.DWORD, ctypes.POINTER(Mode)]
    api.EnumDisplaySettingsW.restype = W.BOOL
    api.ChangeDisplaySettingsW.argtypes = [ctypes.POINTER(Mode), W.DWORD]
    api.ChangeDisplaySettingsW.restype = W.LONG

    def current():
        mode = Mode()
        mode.size = ctypes.sizeof(Mode)
        assert api.EnumDisplaySettingsW(None, 0xFFFFFFFF, ctypes.byref(mode))
        return mode

    before = current()
    chosen = before
    if not adequate(before.width, before.height):
        modes = []
        index = 0
        while True:
            mode = Mode()
            mode.size = ctypes.sizeof(Mode)
            if not api.EnumDisplaySettingsW(None, index, ctypes.byref(mode)):
                break
            if adequate(mode.width, mode.height):
                modes.append(mode)
            index += 1
        assert modes, 'CI desktop cannot contain required 412x860/1280x800 test windows'
        chosen = min(modes, key=lambda m: (m.width * m.height, -m.bits, -m.frequency))
        chosen.fields = 0x80000 | 0x100000  # DM_PELSWIDTH | DM_PELSHEIGHT
        assert api.ChangeDisplaySettingsW(ctypes.byref(chosen), 2) == 0, (
            'CI mode test rejected'
        )
        # Flags 0 changes only this disposable session, never registry settings.
        assert api.ChangeDisplaySettingsW(ctypes.byref(chosen), 0) == 0
    after = current()
    assert adequate(after.width, after.height)
    return {
        'scope': 'Disposable CI desktop only; app viewport sizes unchanged; no registry persistence.',
        'before': [before.width, before.height],
        'after': [after.width, after.height],
        'changed': [before.width, before.height] != [after.width, after.height],
    }
