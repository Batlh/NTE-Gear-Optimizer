"""Hosted real-pointer load-to-visible-menu probe, identical across old/current sources."""

from pathlib import Path
from copy import deepcopy
import functools, json, os, sys, time, uuid, gc, threading, ctypes

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
ROOT, OUT = map(Path, sys.argv[1:3])
COUNT = int(sys.argv[3]) if len(sys.argv) > 3 else 2026
assert COUNT in (0, 1, 700, 2000, 2026)
OUT.mkdir(parents=True, exist_ok=False)
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'tools')]
source = ROOT / 'ci/phase2d2/current_windows.py'
sys.argv = [str(source), '411x860', '1']
raw = source.read_text(encoding='utf-8').split('\napp = Probe()')[0]
raw = raw.replace('build/d2_current_windows', (OUT / 'helper').as_posix())
ns = {'__file__': str(source), '__name__': '_shared_load_menu'}
exec(compile(raw, str(source), 'exec'), ns)
Base = ns['Probe']
Window = ns['Window']
from kivy.metrics import Metrics

assert abs(Metrics.fontscale - 1.0) < 1e-6
from nte_gear_optimizer_app.app import ComparisonApp
from nte_gear_optimizer_app.inventory_store import InventoryStore
from nte_gear_optimizer_app.inventory_canonical import seal
from nte_gear_optimizer_app.inventory_menu import InventoryMenu
from nte_gear_optimizer_app.settings_menu import SettingsMenu
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog

ACTIVE = None
GC_EVENTS = []
GC_START = {}


def gc_observed(phase, info):
    now = time.perf_counter()
    thread = threading.get_ident()
    key = (thread, info['generation'])
    if phase == 'start':
        GC_START[key] = now
    else:
        GC_EVENTS.append(
            {
                'start': GC_START.pop(key, now),
                'end': now,
                'thread': thread,
                'generation': info['generation'],
                'collected': info.get('collected'),
                'uncollectable': info.get('uncollectable'),
            }
        )


def peak_memory():
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [
            ('cb', wintypes.DWORD),
            ('PageFaultCount', wintypes.DWORD),
            ('PeakWorkingSetSize', ctypes.c_size_t),
            ('WorkingSetSize', ctypes.c_size_t),
            ('QuotaPeakPagedPoolUsage', ctypes.c_size_t),
            ('QuotaPagedPoolUsage', ctypes.c_size_t),
            ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t),
            ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
            ('PagefileUsage', ctypes.c_size_t),
            ('PeakPagefileUsage', ctypes.c_size_t),
        ]

    data = Counters()
    data.cb = ctypes.sizeof(data)
    handle = ctypes.windll.kernel32.GetCurrentProcess()
    ctypes.windll.psapi.GetProcessMemoryInfo.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(Counters),
        wintypes.DWORD,
    ]
    assert ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(data), data.cb)
    return {
        'peak_working_set_bytes': data.PeakWorkingSetSize,
        'working_set_bytes': data.WorkingSetSize,
        'peak_private_bytes': data.PeakPagefileUsage,
    }


def wrap(cls, name, section):
    original = getattr(cls, name)

    @functools.wraps(original)
    def measured(self, *args, **kwargs):
        started = time.perf_counter()
        try:
            return original(self, *args, **kwargs)
        finally:
            if ACTIVE is not None and ACTIVE.measuring:
                ACTIVE.spans.append(
                    {
                        'section': section,
                        'start': started,
                        'end': time.perf_counter(),
                        'thread': threading.get_ident(),
                    }
                )

    setattr(cls, name, measured)


for cls, name, section in [
    (InventoryStore, 'load', 'load'),
    (InventoryStore, 'different_stamp_count', 'different_stamp_count'),
    (InventoryStore, 'newer_count', 'newer_count'),
    (InventoryMenu, '_menu', 'menu'),
    (SettingsMenu, 'popup', 'popup'),
]:
    wrap(cls, name, section)


class Probe(Base):
    @property
    def user_data_dir(self):
        return str(OUT / 'app_data')

    def build(self):
        global ACTIVE
        ACTIVE = self
        self.spans = []
        self.main_thread = threading.get_ident()
        self.release = None
        self.target = None
        gc.callbacks.append(gc_observed)
        self.measuring = False
        self.output = None
        catalog = load_extended_catalog()
        records = json.loads(
            (
                ROOT
                / 'tests/fixtures/inventory_2c2b/INVENTAR_TEST_2000_SYNTHETISCH.json'
            ).read_bytes()
        )['records']
        for i in range(26):
            row = deepcopy(records[i])
            row['id'] = str(uuid.UUID(int=i + 1, version=4))
            records.append(seal(row))
        records = records[:COUNT]
        InventoryStore(self.user_data_dir, catalog, 'SYNTHETIC').commit(records=records)
        result = ComparisonApp.build(self)
        # Observe the real hosted OS release, excluding the helper's scheduled
        # focus/window-position delay. No model or button callback is invoked.
        for cls in Base.__mro__:
            click = cls.__dict__.get('click')
            if click is not None and 'native_button' in click.__globals__:
                globals_ = click.__globals__
                original = globals_['native_button']

                def released(widget, pressed, _original=original):
                    if self.measuring and widget is self.target and pressed is False:
                        self.release = time.perf_counter()
                    return _original(widget, pressed)

                globals_['native_button'] = released
                break
        else:
            raise AssertionError('No real OS pointer release observer found')
        Window.bind(on_flip=self.flip)
        return result

    def complete_menu(self):
        popup, buttons = self.active_debug
        if not popup.parent or not buttons:
            return False
        if not {'Konsole planen', 'Module', 'Arks', 'Kassetten'}.issubset(buttons):
            return False
        measured = []
        for widget in popup.walk():
            if not hasattr(widget, 'texture_size') or not getattr(widget, 'text', ''):
                continue
            ready = (
                widget.opacity > 0
                and widget.width > 0
                and widget.height > 0
                and min(widget.texture_size) > 0
                and widget.texture is not None
                and widget.texture.id > 0
                and widget.texture_size[0] <= widget.width + 0.5
                and widget.texture_size[1] <= widget.height + 0.5
                and widget.get_root_window() is not None
            )
            if not ready:
                return False
            measured.append(
                {
                    'text': widget.text,
                    'size': list(widget.size),
                    'pos': list(widget.to_window(widget.x, widget.y)),
                    'texture_size': list(widget.texture_size),
                    'texture_id': widget.texture.id,
                    'opacity': widget.opacity,
                }
            )
        if not measured:
            return False
        self.ready_menu = measured
        return True

    def flip(self, *_):
        if (
            self.measuring
            and self.output is None
            and self.active_debug
            and 'Konsole planen' in self.active_debug[1]
            and any(s['section'] == 'menu' for s in self.spans)
            and self.complete_menu()
        ):
            self.output = time.perf_counter()

    def scenarios(self):
        yield 0.3
        self.click(self.settings_button)
        yield from self.wait(
            lambda: self.active_debug and 'Inventar' in self.active_debug[1],
            'Settings by real released OS click',
        )
        self.measuring = True
        self.target = self.active_debug[1]['Inventar']
        self.click(self.target)
        yield from self.wait(
            lambda: self.output is not None,
            'First actual Window flip with inventory menu',
            20,
        )
        self.measuring = False
        assert len(self.inventory_menu.store.all_records()) == COUNT
        loads = [s for s in self.spans if s['section'] == 'load']
        assert len(loads) == 1
        assert self.release is not None
        self.measurement = {
            'main_thread': self.main_thread,
            'font_requested': 1.0,
            'font_readback': Metrics.fontscale,
            'complete_menu_observations': self.ready_menu,
            'release_to_output_ms': (self.output - self.release) * 1000,
            'release': self.release,
            'output': self.output,
            'gc_events': [
                row
                for row in GC_EVENTS
                if row['end'] >= self.release and row['start'] <= self.output
            ],
            'memory': peak_memory(),
            'gc_enabled': gc.isenabled(),
            'frozen_objects': gc.get_freeze_count(),
            'python_version': sys.version,
            'record_count': COUNT,
            'load_ms': (loads[0]['end'] - loads[0]['start']) * 1000,
            'load_end_to_output_ms': (self.output - loads[0]['end']) * 1000,
            'endpoint': 'Emitted OS mouse release to first Window.on_flip with complete inventory modal; window output proxy, never physical display timing',
            'spans': self.spans,
        }
        self.active_debug[0].export_to_png(str(OUT / 'visible_menu.png'))

    def finish(self):
        Window.unbind(on_flip=self.flip)
        gc.callbacks.remove(gc_observed)
        (OUT / 'RESULT.json').write_text(
            json.dumps(
                {
                    'status': self.result['status'],
                    'measurement': getattr(self, 'measurement', None),
                    'failure': self.result.get('stacktrace'),
                },
                indent=2,
            )
            + '\n',
            encoding='utf-8',
            newline='\n',
        )
        super().finish()


app = Probe()
app.run()
assert app.result['status'] == 'PASS', app.result
