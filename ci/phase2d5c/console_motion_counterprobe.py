"""One exact legacy case; add only real OS hover motion before its first press."""

import hashlib
import json
import os
from pathlib import Path
import sys

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
source = Path('tools/d1_console_windows.py').resolve()
# Match direct execution from tools/ without importing or altering its helpers.
sys.path.insert(0, str(source.parent))
before = source.read_bytes()
text = before.decode('utf-8')
old = '        Clock.schedule_once(lambda _: super(ConsoleProbe, self).click(widget), 0.2)'
new = '''        # A window moved under the stationary OS pointer can leave SDL's
        # cached logical mouse position unchanged. Send actual hover motion,
        # without pressing, before the existing observed-motion press guard.
        Clock.schedule_once(lambda _: pointer(x + 4, y), 0.1)
        Clock.schedule_once(lambda _: super(ConsoleProbe, self).click(widget), 0.2)'''
assert text.count(old) == 1
sys.argv = [str(source), '320x640', '1']
out = Path('build/d5c_motion_counterprobe')
out.mkdir(parents=True, exist_ok=False)
observer = r"""
_original_native = native
_motion_observations = []
def _observe_native_position(widget, stage):
    import ctypes
    from ctypes import wintypes
    api=ctypes.windll.user32
    api.FindWindowW.restype=wintypes.HWND
    api.FindWindowW.argtypes=[wintypes.LPCWSTR,wintypes.LPCWSTR]
    api.GetClientRect.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.RECT)]
    api.GetWindowRect.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.RECT)]
    api.ClientToScreen.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.POINT)]
    handle=api.FindWindowW(None, ns['ComparisonApp'].title)
    rect=wintypes.RECT();win=wintypes.RECT();origin=wintypes.POINT();cursor=wintypes.POINT()
    ok=[bool(api.GetClientRect(handle,ctypes.byref(rect))),bool(api.GetWindowRect(handle,ctypes.byref(win))),bool(api.ClientToScreen(handle,ctypes.byref(origin))),bool(api.GetCursorPos(ctypes.byref(cursor)))]
    x,y=widget.to_window(widget.center_x,widget.center_y)
    _motion_observations.append({'stage':stage,'time':time.perf_counter(),'os_calls_ok':ok,'handle':int(handle or 0),'client':[rect.left,rect.top,rect.right,rect.bottom],'window':[win.left,win.top,win.right,win.bottom],'origin':[origin.x,origin.y],'cursor':[cursor.x,cursor.y],'logical_size':list(Window.size),'system_size':list(Window.system_size),'logical_position':[Window.left,Window.top],'sdl_pointer':list(Window.mouse_pos),'requested':[x,y],'request_os':[origin.x+x,origin.y+Window.height-y]})
    Path('build/d5c_motion_counterprobe/OS_OBSERVATIONS.json').write_text(json.dumps(_motion_observations,indent=2)+'\n',encoding='utf-8',newline='\n')
def native(widget, pressed):
    _observe_native_position(widget,'before_move' if pressed is None else 'before_down' if pressed else 'before_up')
    result=_original_native(widget,pressed)
    _observe_native_position(widget,'after_native')
    if pressed is None:
        Clock.schedule_once(lambda _: _observe_native_position(widget,'after_next_tick'),0.03)
    return result

"""
assert text.count('class ConsoleProbe(Base):')==1
instrumented=text.replace(old,new).replace('class ConsoleProbe(Base):',observer+'class ConsoleProbe(Base):')
try:
    exec(compile(instrumented, str(source), 'exec'), {'__name__': '__main__', '__file__': str(source)})
finally:
    assert source.read_bytes() == before
    (out / 'PROVENANCE.json').write_text(json.dumps({
        'original_driver_sha256': hashlib.sha256(before).hexdigest(),
        'source_unchanged': True, 'case': '320x640 / font1',
        'only_change': 'actual OS hover4px before unchanged observed-motion guard and first press',
        'assertions_unchanged': True, 'deadlines_unchanged': True,
        'synthetic_touch_dispatch': False,
    }, indent=2) + '\n', encoding='utf-8', newline='\n')
