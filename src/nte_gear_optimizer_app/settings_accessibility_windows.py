"""One native UIA button for the canvas gear; ordinary mouse passes to SDL.

Win32 standard BUTTON supplies Name/Invoke. A layered transparent child gives
the semantic target without changing the existing canvas/control framework.
See docs/COMPARISON_STORAGE.md for Microsoft API references.
"""


def settings_command(message, wparam, lparam, child):
    """Standard BUTTON activates through its parent's BN_CLICKED notification."""
    return (
        bool(child)
        and message == 0x0111
        and ((wparam >> 16) & 0xFFFF) == 0
        and lparam == child
    )


def install(app, window, clock):
    import ctypes
    from ctypes import wintypes
    import os

    user = ctypes.WinDLL('user32', use_last_error=True)
    lresult = ctypes.c_ssize_t
    proc_type = ctypes.WINFUNCTYPE(
        lresult, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
    )
    enum_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user.EnumWindows.argtypes = [enum_type, wintypes.LPARAM]
    user.GetWindowThreadProcessId.argtypes = [
        wintypes.HWND,
        ctypes.POINTER(wintypes.DWORD),
    ]
    user.IsWindowVisible.argtypes = [wintypes.HWND]
    user.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user.CreateWindowExW.restype = wintypes.HWND
    user.CreateWindowExW.argtypes = [
        wintypes.DWORD,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        wintypes.DWORD,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.HWND,
        wintypes.HMENU,
        wintypes.HINSTANCE,
        wintypes.LPVOID,
    ]
    user.SetLayeredWindowAttributes.argtypes = [
        wintypes.HWND,
        wintypes.DWORD,
        wintypes.BYTE,
        wintypes.DWORD,
    ]
    user.SetWindowLongPtrW.restype = lresult
    user.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, lresult]
    user.CallWindowProcW.restype = lresult
    user.CallWindowProcW.argtypes = [
        ctypes.c_void_p,
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]
    user.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    user.DestroyWindow.argtypes = [wintypes.HWND]
    bridge = {
        'status': 'PENDING',
        'hwnd': None,
        'parent': None,
        'closed': False,
        'invocations': [],
    }
    controls = ctypes.WinDLL('comctl32', use_last_error=True)
    subclass_type = ctypes.WINFUNCTYPE(
        lresult,
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
        ctypes.c_size_t,
        ctypes.c_size_t,
    )
    controls.SetWindowSubclass.argtypes = [
        wintypes.HWND,
        subclass_type,
        ctypes.c_size_t,
        ctypes.c_size_t,
    ]
    controls.RemoveWindowSubclass.argtypes = [
        wintypes.HWND,
        subclass_type,
        ctypes.c_size_t,
    ]
    controls.DefSubclassProc.restype = lresult
    controls.DefSubclassProc.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]

    def invoke(kind):
        bridge['invocations'].append(kind)
        bridge['invocations'] = bridge['invocations'][-16:]
        clock.schedule_once(lambda _: app.settings_menu.menu(), 0)

    def close():
        if bridge['closed']:
            return
        bridge['closed'] = True
        if bridge.get('parent_callback') is not None:
            controls.RemoveWindowSubclass(
                bridge['parent'], bridge['parent_callback'], 0x2C1
            )
        if bridge['hwnd']:
            user.DestroyWindow(bridge['hwnd'])
            bridge['hwnd'] = None

    bridge['close'] = close

    def geometry(*_):
        if bridge['closed'] or not bridge['hwnd']:
            return
        rect = wintypes.RECT()
        if not user.GetClientRect(bridge['parent'], ctypes.byref(rect)):
            return
        button = app.settings_button
        x, y = button.to_window(*button.pos)
        sx = (rect.right - rect.left) / window.width
        sy = (rect.bottom - rect.top) / window.height
        user.SetWindowPos(
            bridge['hwnd'],
            None,
            round(x * sx),
            round((window.height - y - button.height) * sy),
            max(1, round(button.width * sx)),
            max(1, round(button.height * sy)),
            0x0004 | 0x0010,
        )

    def create(_):
        try:
            matches = []

            def found(hwnd, _):
                pid = wintypes.DWORD()
                user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                name = ctypes.create_unicode_buffer(256)
                user.GetClassNameW(hwnd, name, 256)
                if (
                    pid.value == os.getpid()
                    and name.value == 'SDL_app'
                    and user.IsWindowVisible(hwnd)
                ):
                    matches.append(hwnd)
                return True

            enumerator = enum_type(found)
            user.EnumWindows(enumerator, 0)
            if len(matches) != 1:
                raise RuntimeError('Own SDL parent missing or ambiguous')
            bridge['parent'] = matches[0]
            # LAYERED + TRANSPARENT: documented hit-through to the SDL window.
            hwnd = user.CreateWindowExW(
                0x00080000 | 0x00000020 | 0x08000000,
                'BUTTON',
                'Einstellungen',
                0x40000000 | 0x10000000,
                0,
                0,
                1,
                1,
                matches[0],
                None,
                None,
                None,
            )
            if not hwnd:
                raise ctypes.WinError(ctypes.get_last_error())
            bridge['hwnd'] = hwnd
            if not user.SetLayeredWindowAttributes(hwnd, 0, 1, 2):
                raise ctypes.WinError(ctypes.get_last_error())
            old_proc = [None]

            def messages(hwnd, message, wparam, lparam):
                if message == 0x0084:
                    return -1  # HTTRANSPARENT, never eat a mouse click
                if message == 0x00F5:  # BM_CLICK from UIA InvokePattern
                    invoke('CHILD_BM_CLICK')
                    return 0
                return user.CallWindowProcW(old_proc[0], hwnd, message, wparam, lparam)

            callback = proc_type(messages)
            old_proc[0] = user.SetWindowLongPtrW(
                hwnd, -4, ctypes.cast(callback, ctypes.c_void_p).value
            )
            if not old_proc[0]:
                raise ctypes.WinError(ctypes.get_last_error())
            bridge['callback'] = callback

            def parent_messages(hwnd, message, wparam, lparam, identifier, data):
                if not bridge['closed'] and settings_command(
                    message, wparam, lparam, bridge['hwnd']
                ):
                    invoke('PARENT_BN_CLICKED')
                    return 0
                return controls.DefSubclassProc(hwnd, message, wparam, lparam)

            parent_callback = subclass_type(parent_messages)
            if not controls.SetWindowSubclass(
                bridge['parent'], parent_callback, 0x2C1, 0
            ):
                raise ctypes.WinError(ctypes.get_last_error())
            bridge['parent_callback'] = parent_callback
            app.settings_button.bind(pos=geometry, size=geometry)
            geometry()
            bridge['status'] = 'REGISTERED_WINDOWS_UIA_TARGET'
        except Exception as error:
            bridge['status'] = 'UNVERIFIED_' + type(error).__name__
            app.debug.journal.emit('settings_accessibility_error', reason=str(error))
            close()

    clock.schedule_once(create, 0)
    return bridge
