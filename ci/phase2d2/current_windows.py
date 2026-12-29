"""CI-only Windows pointer/name/layout regression using actual app widgets."""

from pathlib import Path
import os, sys, json, subprocess

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
root = Path.cwd()
if len(sys.argv) == 1:
    codes = []
    for size in ['900x700', '1280x720', '412x860', '320x640']:
        for font in ['1', '1.3']:
            codes.append(
                subprocess.run(
                    [sys.executable, __file__, size, font], check=False, timeout=420
                ).returncode
            )
    assert codes == [0] * 8, codes
    raise SystemExit(0)
size, font = sys.argv[1:]
os.environ.update(KIVY_METRICS_DENSITY='1', KIVY_METRICS_FONTSCALE=font)
source = root / 'tools/d1_console_windows.py'
sys.path.insert(0, str(root / 'tools'))
sys.argv = [str(source), size, font]
prefix = (
    source.read_text(encoding='utf-8')
    .split('\napp = ConsoleProbe()')[0]
    .replace('build/d1_console_windows', 'build/d2_current_windows')
)
ns = {'__file__': str(source), '__name__': '_d2_current_windows'}
exec(compile(prefix, str(source), 'exec'), ns)
Base, Window, out = ns['ConsoleProbe'], ns['Window'], ns['out']
from kivy.core.clipboard import Clipboard
import ctypes
from nte_gear_optimizer_app import console_plans as C
from nte_gear_optimizer_app.console_transfer import encode


def key(code, up=False):
    scan = ctypes.windll.user32.MapVirtualKeyW(code, 0)
    extended = code in {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E}
    ctypes.windll.user32.keybd_event(
        code, scan, (2 if up else 0) | (1 if extended else 0), 0
    )


def paste(widget, text):
    # Native virtual-key + real scan code; extended navigation keys must not be
    # sent as scan-code zero (the first probe omitted this OS input detail).
    assert widget.focus
    key(0x23)
    yield 0.08
    key(0x23, True)
    yield 0.05
    assert widget.cursor_index() == len(widget.text), (
        'Native End key did not reach caret'
    )
    for _ in range(len(widget.text)):
        key(0x08)
        yield 0.05
        key(0x08, True)
        yield 0.05
    assert widget.text == '', 'Native deletion did not clear the focused field'
    Clipboard.copy(text)
    key(0x11)
    yield 0.06
    key(0x56)
    yield 0.08
    key(0x56, True)
    yield 0.03
    key(0x11, True)
    yield 0.08


class Probe(Base):
    def click(self, widget):
        # The hosted desktop is 1024px wide, but the required logical app is
        # 1280px. Verify the actual Win32 client origin after moving the window;
        # a cached SDL mouse coordinate alone does not prove a clickable point.
        from ctypes import wintypes

        api = ctypes.windll.user32
        api.FindWindowW.restype = wintypes.HWND
        api.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        api.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
        api.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        api.SetWindowPos.argtypes = [
            wintypes.HWND,
            wintypes.HWND,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_uint,
        ]
        handle = api.FindWindowW(None, self.title)
        assert handle
        origin, rect = wintypes.POINT(0, 0), wintypes.RECT()
        assert api.ClientToScreen(handle, ctypes.byref(origin))
        assert api.GetWindowRect(handle, ctypes.byref(rect))
        x, y = widget.to_window(widget.center_x, widget.center_y)
        screen_x, screen_y = origin.x + x, origin.y + Window.height - y
        wanted_x, wanted_y = api.GetSystemMetrics(0) // 2, api.GetSystemMetrics(1) // 2
        assert api.SetWindowPos(
            handle,
            None,
            round(rect.left + wanted_x - screen_x),
            round(rect.top + wanted_y - screen_y),
            0,
            0,
            0x0001 | 0x0004 | 0x0010,
        )

        def moved(_):
            actual = wintypes.POINT(0, 0)
            assert api.ClientToScreen(handle, ctypes.byref(actual))
            xx, yy = widget.to_window(widget.center_x, widget.center_y)
            point = [actual.x + xx, actual.y + Window.height - yy]
            self.evidence.append(
                {
                    'verified_win32_click_point': point,
                    'desktop': [api.GetSystemMetrics(0), api.GetSystemMetrics(1)],
                    'logical_window': list(Window.size),
                }
            )
            assert 0 < point[0] < api.GetSystemMetrics(0) and 0 < point[
                1
            ] < api.GetSystemMetrics(1)
            super(Base, self).click(widget)

        ns['Clock'].schedule_once(moved, 0.12)

    def choose_visible_module(self, c):
        # Reuse the accepted visible-intersection path rather than the centre
        # of a partially clipped pooled widget. Wait for on_release explicitly.
        yield from self.wait(lambda: bool(c.selector.rows), 'Module rows ready')
        sx, sy = c.selector.to_window(*c.selector.pos)
        target = None
        for identifier, _, widget in c.selector.rendered_rows():
            x, y = widget.to_window(*widget.pos)
            low, high = max(y, sy), min(y + widget.height, sy + c.selector.height)
            if high - low >= 40:
                target = (identifier, (x + widget.width / 2, (low + high) / 2))
                break
        assert target is not None
        identifier, point = target
        yield from self.tap_point(*point)
        yield from self.wait(
            lambda: c.selected == identifier, 'Native module tap on_release'
        )

    def scenarios(self):
        yield 0.5
        # A previous process may leave the physical cursor exactly at this
        # target while the new SDL process starts with mouse_pos=(0,0).
        # Actual OS motion, one click, same three-second release deadline.
        x, y = self.settings_button.to_window(
            self.settings_button.center_x, self.settings_button.center_y
        )
        yield from self.position_gesture((x, y), (x, y))
        ns['pointer'](x + 12, y)
        yield 0.05
        self.click(self.settings_button)
        yield 0.25
        yield from self.wait_click(
            lambda: bool(self.active_debug), 'Open settings by OS click'
        )
        yield from self.action('Inventar')
        yield from self.wait(lambda: self.inventory_menu.store is not None, 'Inventory')
        yield from self.action('Konsole planen')
        c = self.inventory_menu.console
        yield from self.wait(lambda: c.popup is not None and c.selector.rows, 'Console')
        yield 0.4
        if Window.width > Window.height:
            assert c.board.right <= c.selector.x + 2, (
                c.board.pos,
                c.board.size,
                c.selector.pos,
                c.selector.size,
            )
            assert c.selector.height >= 176
        self.capture_view(out, 'console_layout')
        self.click(c.plan_button)
        yield 0.2
        yield from self.action('Umbenennen')
        widget = self.settings_menu.name_input
        self.click(widget)
        yield 0.25
        yield from self.wait_click(lambda: widget.focus, 'Focused native text field')
        plan_name = 'D2_WINDOWS_PRIVATE_Äß'
        yield from paste(widget, plan_name)
        yield 0.3
        assert widget.text == plan_name
        yield from self.action('Übernehmen')
        yield 0.3
        assert c.plan['name'] == plan_name
        self.click(c.plan_button)
        yield 0.2
        yield from self.action('Umbenennen')
        self.click(self.settings_menu.name_input)
        yield 0.25
        yield from self.wait_click(
            lambda: self.settings_menu.name_input.focus, 'Focused cancel-name field'
        )
        yield from paste(self.settings_menu.name_input, 'D2_CANCEL_PRIVATE')
        yield 0.2
        yield from self.action('Abbrechen')
        assert c.plan['name'] == plan_name
        original_id = c.plan['id']
        yield from self.choose_visible_module(c)
        self.click(c.plan_button)
        yield 0.2
        yield from self.action('Kopieren')
        assert c.selected is None
        assert 'Leuchtendes Feld antippen' not in c.footer.text
        # Cover the remaining two required transitions through actual controls.
        copied_id = c.plan['id']
        yield from self.wait(
            lambda: any(p['id'] == copied_id for p in c.store.plans),
            'Copied plan saved before selector',
        )
        yield from self.choose_visible_module(c)
        self.click(c.plan_button)
        yield 0.2
        yield from self.action('Pläne öffnen')
        yield from self.wait(
            lambda: self.active_selector and self.active_selector[2].rendered_rows(),
            'Saved plan selector',
        )
        original_row = next(
            row
            for row in self.active_selector[2].rendered_rows()
            if row[0] == original_id
        )
        self.click(original_row[2])
        yield from self.wait(
            lambda: c.popup is not None and c.plan['id'] == original_id,
            'Original plan opened by OS pointer',
        )
        assert c.selected is None
        assert 'Leuchtendes Feld antippen' not in c.footer.text
        yield from self.choose_visible_module(c)
        self.click(c.plan_button)
        yield 0.2
        yield from self.action('Plan löschen')
        yield from self.action('Löschen bestätigen')
        yield from self.wait(
            lambda: (
                c.popup is not None
                and c.plan['id'] != original_id
                and not any(p['id'] == original_id for p in c.store.plans)
            ),
            'Selected original deleted; remaining plan shown',
        )
        assert c.selected is None
        assert 'Leuchtendes Feld antippen' not in c.footer.text
        yield from self.choose_visible_module(c)
        self.click(c.plan_button)
        yield 0.2
        yield from self.action('Neuer Plan')
        assert c.selected is None
        assert 'Leuchtendes Feld antippen' not in c.footer.text
        yield from self.choose_visible_module(c)
        self.click(c.plan_button)
        yield 0.25
        yield from self.action('Zurück zum Inventar')
        assert c.selected is None
        # Invoke the same document-receive boundary; native file picker covered Android.
        payload = encode([dict(C.new_plan('AKANE'), id='synthetic-receive')])
        c.import_payload(payload)
        yield from self.wait(
            lambda: any(p['id'] == 'synthetic-receive' for p in c.store.plans),
            'Console import receive',
        )
        yield from self.wait(
            lambda: (
                self.active_selector
                and self.active_selector[0] == 'Konsole – Importergebnis'
                and bool(self.active_selector[2].rendered_rows())
            ),
            'Virtual plan import result',
        )
        assert len(self.active_selector[2].entries) == 1
        assert 'übernommen' in self.active_selector[2].entries[0][0]
        self.click(self.active_selector[3])
        yield from self.wait(lambda: self.active_selector is None, 'Close import list')
        yield 0.2
        self.click(c.plan_button)
        yield from self.action('Zurück zum Inventar')
        yield from self.action('Zurück')
        yield from self.action('Vergleich speichern unter')
        yield 0.2
        widget = self.settings_menu.name_input
        self.click(widget)
        yield 0.25
        yield from self.wait_click(lambda: widget.focus, 'Focused native text field')
        compare_name = 'D2_WINDOWS_COMPARE_Äß'
        yield from paste(widget, compare_name)
        yield 0.3
        assert widget.text == compare_name
        yield from self.action('Speichern')
        yield 0.4
        for full in [False, True]:
            report = self.debug.journal.report(
                self.debug.device(), self.debug.state(), full=full
            )
            (out / ('REPORT_FULL.txt' if full else 'REPORT_SHORT.txt')).write_text(
                report, encoding='utf-8', newline='\n'
            )
            assert all(
                name not in report
                for name in [plan_name, compare_name, 'D2_CANCEL_PRIVATE']
            )
        self.evidence.append(
            {
                'case': 'D2_NATIVE_NAME_LAYOUT_SELECTION_IMPORT_PRIVACY',
                'status': 'PASS',
                'size': size,
                'font': font,
            }
        )


app = Probe()
app.run()
assert app.result['status'] == 'PASS', app.result
