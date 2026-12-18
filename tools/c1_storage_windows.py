"""CI-only Windows OS input and real native JSON file dialogs, two processes."""

import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import ctypes
from ctypes import wintypes

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
root = Path(__file__).resolve().parents[1]
base = root / 'build/c1_storage_windows'
base.mkdir(parents=True, exist_ok=True)
if len(sys.argv) == 1:
    codes = []
    for mode in ('prepare', 'reopen'):
        try:
            code = subprocess.run(
                [sys.executable, __file__, mode], check=False, timeout=240
            ).returncode
        except subprocess.TimeoutExpired:
            # Only our isolated CI child is terminated by subprocess.run;
            # already written failure evidence is kept and CI stays FAIL.
            (base / ('timeout_' + mode + '.json')).write_text(
                json.dumps(
                    {
                        'status': 'FAIL',
                        'reason': 'OWN_TEST_PROCESS_TIMEOUT',
                        'seconds': 240,
                        'mode': mode,
                    }
                ),
                encoding='utf-8',
                newline='\n',
            )
            code = 124
        codes.append(code)
    assert codes == [0, 0], codes
    raise SystemExit(0)
mode = sys.argv[1]
assert mode in ('prepare', 'reopen')
source = root / 'tools/a3_desktop_fields.py'
prefix = source.read_text(encoding='utf-8').split('\napp = FieldProbe()')[0]
prefix = prefix.replace(
    'out = Path(sys.argv[1])', "out = Path('build/c1_storage_windows/" + mode + "')"
)
ns = {'__file__': str(source), '__name__': '_c1_windows_native_helpers'}
exec(compile(prefix, str(source), 'exec'), ns)
Base, Clock, out = ns['FieldProbe'], ns['Clock'], ns['out']


def keys(text):
    for ch in text:
        key = ord(ch.upper())
        ctypes.windll.user32.keybd_event(key, 0, 0, 0)
        ctypes.windll.user32.keybd_event(key, 0, 2, 0)


def unicode_keys(text):
    # Win64 INPUT/KEYBDINPUT, KEYEVENTF_UNICODE. This is actual CI OS input,
    # not a model/property override and not a local-user desktop operation.
    class Keyboard(ctypes.Structure):
        _fields_ = [
            ('vk', wintypes.WORD),
            ('scan', wintypes.WORD),
            ('flags', wintypes.DWORD),
            ('time', wintypes.DWORD),
            ('extra', ctypes.c_size_t),
        ]

    class Union(ctypes.Union):
        _fields_ = [('keyboard', Keyboard), ('mouse_size', ctypes.c_byte * 32)]

    class Input(ctypes.Structure):
        _fields_ = [('kind', wintypes.DWORD), ('data', Union)]

    assert ctypes.sizeof(Input) == 40
    api = ctypes.windll.user32
    api.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(Input), ctypes.c_int]
    api.SendInput.restype = wintypes.UINT
    units = text.encode('utf-16-le')
    for offset in range(0, len(units), 2):
        unit = int.from_bytes(units[offset : offset + 2], 'little')
        events = (Input * 2)()
        for index, flags in enumerate((4, 6)):
            events[index].kind = 1
            events[index].data.keyboard = Keyboard(0, unit, flags, 0, 0)
        assert api.SendInput(2, events, ctypes.sizeof(Input)) == 2


def native_focus(api, hwnd):
    class Gui(ctypes.Structure):
        _fields_ = [
            ('size', wintypes.DWORD),
            ('flags', wintypes.DWORD),
            ('active', wintypes.HWND),
            ('focus', wintypes.HWND),
            ('capture', wintypes.HWND),
            ('menu', wintypes.HWND),
            ('move', wintypes.HWND),
            ('caret', wintypes.HWND),
            ('rect', wintypes.RECT),
        ]

    api.GetGUIThreadInfo.argtypes = [wintypes.DWORD, ctypes.POINTER(Gui)]
    thread = api.GetWindowThreadProcessId(hwnd, None)
    info = Gui()
    info.size = ctypes.sizeof(Gui)
    assert info.size == 72
    assert api.GetGUIThreadInfo(thread, ctypes.byref(info))
    return info.focus


def native_file_dialog(title, path, state):
    dialog = None
    try:
        api = ctypes.windll.user32
        api.FindWindowW.restype = wintypes.HWND
        api.GetDlgItem.restype = wintypes.HWND
        api.FindWindowExW.restype = wintypes.HWND
        api.GetParent.restype = wintypes.HWND
        api.GetParent.argtypes = [wintypes.HWND]
        api.IsWindowVisible.argtypes = [wintypes.HWND]
        api.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        api.GetDlgCtrlID.argtypes = [wintypes.HWND]
        api.GetWindowThreadProcessId.argtypes = [
            wintypes.HWND,
            ctypes.POINTER(wintypes.DWORD),
        ]
        api.PostMessageW.argtypes = [
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        ]
        api.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        api.GetDlgItem.argtypes = [wintypes.HWND, ctypes.c_int]
        api.SendMessageW.argtypes = [
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        ]
        deadline = time.monotonic() + 15
        dialog = None
        while time.monotonic() < deadline:
            dialog = api.FindWindowW('#32770', title)
            if dialog:
                break
            time.sleep(0.05)
        assert dialog, 'Real native dialog not found: ' + title
        owner = wintypes.DWORD()
        api.GetWindowThreadProcessId(dialog, ctypes.byref(owner))
        state['dialog_pid'] = owner.value
        assert owner.value == os.getpid(), 'Refuse foreign dialog'
        edits = []
        children = []
        callback_type = ctypes.WINFUNCTYPE(
            wintypes.BOOL, wintypes.HWND, wintypes.LPARAM
        )

        def child(hwnd, _):
            name = ctypes.create_unicode_buffer(256)
            api.GetClassNameW(hwnd, name, 256)
            if len(children) < 60:
                children.append(
                    {
                        'class': name.value,
                        'control_id': api.GetDlgCtrlID(hwnd),
                        'visible': bool(api.IsWindowVisible(hwnd)),
                    }
                )
            if name.value == 'Edit' and api.IsWindowVisible(hwnd):
                edits.append(hwnd)
            return True

        api.EnumChildWindows.argtypes = [wintypes.HWND, callback_type, wintypes.LPARAM]
        api.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        api.SetForegroundWindow.argtypes = [wintypes.HWND]
        callback = callback_type(child)
        ready_deadline = time.monotonic() + 15
        previous = None
        stable = 0
        while time.monotonic() < ready_deadline:
            edits.clear()
            children.clear()
            api.EnumChildWindows(dialog, callback, 0)
            signature = tuple(edits)
            stable = stable + 1 if signature and signature == previous else 0
            previous = signature
            if api.IsWindowVisible(dialog) and signature and stable >= 2:
                break
            time.sleep(0.05)
        state['dialog_visible'] = bool(api.IsWindowVisible(dialog))
        state['native_children'] = list(children)
        state['native_editors'] = [
            {
                'hwnd': hwnd,
                'control_id': api.GetDlgCtrlID(hwnd),
                'parent_control_id': api.GetDlgCtrlID(api.GetParent(hwnd)),
            }
            for hwnd in edits
        ]
        assert state['dialog_visible'] and stable >= 2, state
        assert len(edits) == 1, (
            'Ambiguous native filename editors',
            state['native_editors'],
        )
        api.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]

        def editor_text():
            buffer = ctypes.create_unicode_buffer(32768)
            api.GetWindowTextW(edits[0], buffer, len(buffer))
            return buffer.value

        state['filename_before'] = editor_text()
        state['expected_path'] = str(path.resolve())
        editor_rect = wintypes.RECT()
        assert api.GetWindowRect(edits[0], ctypes.byref(editor_rect))
        api.SetForegroundWindow(dialog)
        api.SetCursorPos(
            (editor_rect.left + editor_rect.right) // 2,
            (editor_rect.top + editor_rect.bottom) // 2,
        )
        api.mouse_event(0x0002, 0, 0, 0, 0)
        api.mouse_event(0x0004, 0, 0, 0, 0)
        focus_deadline = time.monotonic() + 5
        while native_focus(api, dialog) != edits[0]:
            assert time.monotonic() < focus_deadline, 'Filename editor not focused'
            time.sleep(0.02)
        state['focused_editor'] = native_focus(api, dialog)
        api.keybd_event(17, 0, 0, 0)
        api.keybd_event(65, 0, 0, 0)
        api.keybd_event(65, 0, 2, 0)
        api.keybd_event(17, 0, 2, 0)
        unicode_keys(state['expected_path'])
        typed_deadline = time.monotonic() + 5
        while editor_text() != state['expected_path']:
            assert time.monotonic() < typed_deadline, (
                'Filename actual input mismatch',
                editor_text(),
            )
            time.sleep(0.02)
        state['filename_after'] = editor_text()
        button = api.GetDlgItem(dialog, 1)
        assert button
        rect = wintypes.RECT()
        assert api.GetWindowRect(button, ctypes.byref(rect))
        api.SetForegroundWindow(dialog)
        api.SetCursorPos((rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2)
        time.sleep(0.1)
        api.mouse_event(0x0002, 0, 0, 0, 0)
        time.sleep(0.08)
        api.mouse_event(0x0004, 0, 0, 0, 0)
        state['native_dialog'] = 'ACTION_SENT_AWAITING_PRODUCT_RESULT'
    except Exception:
        import traceback

        state['error'] = traceback.format_exc()
        if dialog:
            try:
                owner = wintypes.DWORD()
                api.GetWindowThreadProcessId(dialog, ctypes.byref(owner))
                if owner.value == os.getpid():
                    api.PostMessageW(dialog, 0x0010, 0, 0)
                    state['own_failed_dialog_close_requested'] = True
            except Exception as cleanup_error:
                state['cleanup_error'] = str(cleanup_error)


def invoke_settings_uia(state, hwnd):
    from c1_windows_uia import invoke_button

    try:
        state['native'] = {}
        state['uia'] = invoke_button(hwnd, state['native'])
    except Exception:
        import traceback

        state['error'] = traceback.format_exc()


class StorageProbe(Base):
    def finish(self):
        bridge = getattr(self, 'settings_accessibility', None) or {}
        diagnostics = {
            'semantic_probe': getattr(self, 'semantic_probe', None),
            'file_dialog_runs': [
                dict(row) for row in getattr(self, 'file_dialog_runs', [])
            ],
            'bridge': {
                k: bridge.get(k)
                for k in ('status', 'hwnd', 'parent', 'closed', 'invocations')
            },
        }
        (out / 'native_semantic_state.json').write_text(
            json.dumps(diagnostics, ensure_ascii=False, indent=2),
            encoding='utf-8',
            newline='\n',
        )
        super().finish()

    @property
    def user_data_dir(self):
        # Isolated runner app directory, identical across these two processes.
        return str(base / 'app_data')

    def wait(self, predicate, message, seconds=15):
        deadline = time.monotonic() + seconds
        while not predicate():
            assert time.monotonic() < deadline, message
            yield 0.05

    def action(self, prefix):
        yield from self.wait(
            lambda: self.active_debug is not None, 'No settings dialog'
        )
        buttons = self.active_debug[1]
        matches = [b for k, b in buttons.items() if k.startswith(prefix)]
        assert len(matches) == 1, (prefix, list(buttons))
        button = matches[0]
        if self.active_debug_scroll:
            self.active_debug_scroll.scroll_to(button, padding=10, animate=False)
        # Observe final geometry before the one mouse move/click. The second
        # artefact proved a 3 px target movement after scroll_to; do not widen
        # pointer tolerance or repeat clicks to hide it.
        previous = None
        stable = 0
        deadline = time.monotonic() + 3
        while stable < 3:
            center = button.to_window(button.center_x, button.center_y)
            stable = (
                stable + 1
                if previous is not None
                and max(abs(a - b) for a, b in zip(center, previous)) < 0.1
                else 0
            )
            previous = center
            assert time.monotonic() < deadline, 'Settings layout did not settle'
            yield 0.05
        popup = self.active_debug[0]
        self.click(button)
        yield from self.wait_click(
            lambda: self.active_debug is None or self.active_debug[0] is not popup,
            'native action ' + prefix,
        )

    def scenarios(self):
        self.file_dialog_runs = []
        if mode == 'prepare':
            assert self.vm.ark_level == ''
            field = self.inputs[('level', 'ArkLevel')]
            self.scroll.scroll_to(field, padding=30)
            yield 0.4
            self.click(field)
            yield from self.wait(lambda: field.focus, 'Ark level not focused')
            keys('80')
            yield from self.wait(lambda: field.text == '80', 'OS input missing')
            self.click(self.next_button)
            yield from self.wait(lambda: self.vm.step == 1, 'Step not advanced')
            yield from self.wait(
                lambda: (
                    self.persistence.store.path.exists()
                    and self.persistence.pending is None
                ),
                'Autosave not durable',
            )
            self.evidence.append(
                {
                    'name': 'WINDOWS_OS_INPUT_AUTOSAVE',
                    'status': 'PASS',
                    'ark_level': self.vm.ark_level,
                }
            )
            semantic = {}
            self.semantic_probe = semantic
            threading.Thread(
                target=invoke_settings_uia,
                args=(semantic, self.settings_accessibility['hwnd']),
                daemon=True,
            ).start()
            yield from self.wait(
                lambda: self.active_debug is not None or 'error' in semantic,
                'UIA settings invoke not delivered',
                25,
            )
            yield from self.wait(
                lambda: 'uia' in semantic or 'error' in semantic, 'UIA result absent'
            )
            if 'error' in semantic:
                # Preserve FAIL. Independent physical mouse/storage cases can
                # still give useful evidence; no API/app-state injection.
                self.evidence.append(
                    {
                        'name': 'WINDOWS_SETTINGS_UIA_NAME_INVOKE',
                        'status': 'FAIL',
                        'error': semantic['error'],
                    }
                )
                self.semantic_failure = semantic['error']
                self.click(self.settings_button)
                yield from self.wait(
                    lambda: self.active_debug is not None,
                    'Ordinary settings click did not open',
                )
            else:
                assert semantic['uia']['name'] == 'Einstellungen'
                assert semantic['uia']['control_type'] == 'ControlType.Button'
                self.evidence.append(
                    {
                        'name': 'WINDOWS_SETTINGS_UIA_NAME_INVOKE',
                        'status': 'PASS',
                        'uia': semantic['uia'],
                    }
                )
            assert not any(
                k.startswith('Bildschirm anlassen') for k in self.active_debug[1]
            )
            yield from self.action('Vergleich speichern unter')
            name = self.settings_menu.name_input
            self.click(name)
            yield from self.wait_click(lambda: name.focus, 'comparison name focused')
            api = ctypes.windll.user32
            api.GetFocus.restype = wintypes.HWND
            focused = api.GetFocus()
            self.evidence.append(
                {
                    'name': 'WINDOWS_NATIVE_KEYBOARD_OWNER',
                    'hwnd': focused,
                    'expected_sdl_parent': self.settings_accessibility['parent'],
                }
            )
            assert focused == self.settings_accessibility['parent'], (
                'Keyboard retained by native proxy instead of SDL host'
            )
            keys('ciwin')
            yield from self.wait(lambda: name.text == 'ciwin', 'Name input missing')
            yield from self.action('Speichern')
            yield from self.wait(
                lambda: (
                    len(self.persistence.store.records) == 1
                    and self.active_selector is not None
                ),
                'Named comparison callback/list missing',
            )
            if self.active_selector:
                self.click(self.active_selector[3])
                yield from self.wait_click(
                    lambda: self.active_selector is None,
                    'Saved list closed before next action',
                )
            self.click(self.settings_button)
            yield 0.4
            export_path = base / 'NTE_Vergleiche_CI.json'
            dialog = {}
            self.file_dialog_runs.append(dialog)
            threading.Thread(
                target=native_file_dialog,
                args=('Vergleiche exportieren', export_path, dialog),
                daemon=True,
            ).start()
            yield from self.action('Alle Vergleiche exportieren')
            yield from self.wait(
                lambda: export_path.exists() or 'error' in dialog,
                'Export not completed',
                20,
            )
            assert 'error' not in dialog, dialog
            doc = json.loads(export_path.read_text(encoding='utf-8'))
            assert (
                len(doc['records']) == 1
                and doc['records'][0]['state']['ark_level'] == '80'
            )
            self.evidence.append(
                {
                    'name': 'WINDOWS_NATIVE_EXPORT_DIALOG',
                    'status': 'PASS',
                    'dialog': dialog,
                }
            )
            doc['records'][0]['state']['ark_level'] = '79'
            tampered = base / 'NTE_Vergleiche_modified.json'
            tampered.write_text(
                json.dumps(doc, ensure_ascii=False), encoding='utf-8', newline='\n'
            )
            self.click(self.settings_button)
            yield 0.4
            dialog = {}
            self.file_dialog_runs.append(dialog)
            threading.Thread(
                target=native_file_dialog,
                args=('Vergleiche importieren', tampered, dialog),
                daemon=True,
            ).start()
            yield from self.action('Vergleiche importieren')
            yield from self.wait(
                lambda: len(self.persistence.store.records) == 2 or 'error' in dialog,
                'Import not completed',
                20,
            )
            assert 'error' not in dialog, dialog
            assert self.persistence.store.records[-1]['modified'] is True
            self.evidence.append(
                {
                    'name': 'WINDOWS_NATIVE_IMPORT_MARKED',
                    'status': 'PASS',
                    'dialog': dialog,
                }
            )
            # Import 200 synthetic copies through the same actual system dialog.
            # Values come mechanically from the just-exported native input.
            from copy import deepcopy
            from nte_gear_optimizer_app.comparison_storage import seal

            bulk = json.loads(export_path.read_text(encoding='utf-8'))
            original = deepcopy(bulk['records'][0])
            bulk['records'] = []
            for index in range(200):
                row = deepcopy(original)
                row['id'] = 'synthetic-' + str(index)
                row['name'] = 'Lasttest ' + str(index).zfill(3)
                bulk['records'].append(seal(row))
            bulk_path = base / 'NTE_200_synthetic.json'
            bulk_path.write_text(
                json.dumps(bulk, ensure_ascii=False), encoding='utf-8', newline='\n'
            )
            yield from self.wait(
                lambda: (
                    self.active_selector is not None
                    and self.active_selector[0] == 'Import – Ergebnis je Vergleich'
                ),
                'Comparison import result selector missing',
            )
            assert self.active_selector[3].text == 'Schließen'
            self.click(self.active_selector[3])
            yield from self.wait_click(
                lambda: self.active_selector is None, 'Close comparison import result'
            )
            self.click(self.settings_button)
            yield 0.4
            dialog = {}
            self.file_dialog_runs.append(dialog)
            threading.Thread(
                target=native_file_dialog,
                args=('Vergleiche importieren', bulk_path, dialog),
                daemon=True,
            ).start()
            yield from self.action('Vergleiche importieren')
            yield from self.wait(
                lambda: len(self.persistence.store.records) == 202 or 'error' in dialog,
                '200-record import not completed',
                25,
            )
            assert 'error' not in dialog, dialog
            self.evidence.append(
                {
                    'name': 'WINDOWS_NATIVE_200_RECORD_IMPORT',
                    'status': 'PASS',
                    'records': 202,
                }
            )
        else:
            assert self.vm.step == 1 and self.vm.ark_level == '80'
            assert len(self.persistence.store.records) == 202
            assert sum(r['modified'] for r in self.persistence.store.records) == 1
            self.evidence.append(
                {
                    'name': 'WINDOWS_RESTART_RESTORE',
                    'status': 'PASS',
                    'ark_level': self.vm.ark_level,
                }
            )
            self.evidence.append(
                {
                    'name': 'WINDOWS_VALIDATED_LOAD_202_TIMING',
                    'status': 'MEASURED',
                    'records': 202,
                    'duration_ms': round(self.persistence.load_ms, 3),
                    'scope': 'Actual app startup validated-file load; no synthetic delay threshold claim',
                }
            )
            self.click(self.settings_button)
            yield 0.4
            yield from self.action('Gespeicherte Vergleiche')
            yield from self.wait(
                lambda: self.active_selector is not None, 'Saved list not visible'
            )
            yield 0.2
            rows = self.selector_rows
            assert len(self.active_selector[2].entries) == 202
            assert 0 < len(rows) < 40, 'Saved list did not retain bounded rendering'
            timings = [
                r
                for r in self.debug.journal.events()
                if r.get('event') == 'performance'
                and r.get('operation') == 'selector_build'
                and r.get('selector') == 'Gespeicherte Vergleiche (202)'
            ]
            assert timings, 'No measured saved-selector build'
            self.evidence.append(
                {
                    'name': 'WINDOWS_SAVED_202_VISIBLE',
                    'status': 'PASS',
                    'rendered_rows': len(rows),
                    'timing': timings[-1],
                }
            )
            self.capture_view(out, 'saved_202')
        yield 0.5
        assert not getattr(self, 'semantic_failure', None), self.semantic_failure


app = StorageProbe()
app.run()
assert app.result['status'] == 'PASS', app.result
