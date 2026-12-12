"""CI-only startup A/B on isolated copies, without setting widget/model values."""

import json, os, shutil, statistics, subprocess, sys, time
from pathlib import Path

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
root = Path(__file__).resolve().parents[1]
out = root / 'build/c2b_startup_windows'
if len(sys.argv) == 1:
    out.mkdir(parents=True, exist_ok=False)
    source = root / 'build/c2_inventory_windows/app_data'
    assert (source / 'inventory/inventory.json').exists()
    results = []
    for pair in range(3):
        for mode in ('empty', 'full'):
            case = out / f'{pair}_{mode}'
            case.mkdir()
            shutil.copytree(
                source,
                case / 'app_data',
                ignore=shutil.ignore_patterns('inventory') if mode == 'empty' else None,
            )
            env = dict(
                os.environ,
                KIVY_HOME=str(case / 'kivy_home'),
                KIVY_NO_ARGS='1',
                NTE_TEST_MODE='a4_performance',
            )
            subprocess.run(
                [sys.executable, __file__, str(case)], check=True, env=env, timeout=90
            )
            results.append(
                {
                    'pair': pair,
                    'mode': mode,
                    **json.loads((case / 'startup.json').read_text(encoding='utf-8')),
                }
            )
    deltas = [
        results[2 * i + 1]['process_to_first_flip_ms']
        - results[2 * i]['process_to_first_flip_ms']
        for i in range(3)
    ]
    local = [
        results[2 * i + 1]['on_start_to_first_flip_ms']
        - results[2 * i]['on_start_to_first_flip_ms']
        for i in range(3)
    ]
    measured = {
        'rows': results,
        'paired_process_delta_ms': deltas,
        'paired_on_start_delta_ms': local,
        'median_process_delta_ms': statistics.median(deltas),
        'median_on_start_delta_ms': statistics.median(local),
        'goal_ms': 50,
        'goal_status': 'MET'
        if statistics.median(deltas) <= 50 and statistics.median(local) <= 50
        else 'OPEN_NOT_MET',
        'scope': 'Three fresh processes per condition, same saved comparison inputs/references; only own inventory present/absent. OS/import/GL startup jitter remains in process wall time; no Samsung inference.',
    }
    (out / 'result.json').write_text(
        json.dumps(measured, indent=2) + '\n', encoding='utf-8', newline='\n'
    )
    print(json.dumps({k: v for k, v in measured.items() if k != 'rows'}))
    if measured['goal_status'] != 'MET':
        print(
            '::warning::2C2B startup target not met; see measured result, no PASS claimed'
        )
    raise SystemExit(0)
case = Path(sys.argv[1])
started = time.perf_counter()
sys.path.insert(0, str(root / 'src'))
from nte_gear_optimizer_app.app import ComparisonApp
from kivy.clock import Clock
from kivy.core.window import Window


class StartupProbe(ComparisonApp):
    @property
    def user_data_dir(self):
        return str(case / 'app_data')

    def on_start(self):
        self.started_on_start = time.perf_counter()
        Window.bind(on_flip=self.first_flip)
        return super().on_start()

    def first_flip(self, *args):
        Window.unbind(on_flip=self.first_flip)
        now = time.perf_counter()
        (case / 'startup.json').write_text(
            json.dumps(
                {
                    'process_to_first_flip_ms': (now - started) * 1000,
                    'on_start_to_first_flip_ms': (now - self.started_on_start) * 1000,
                    'inventory_loading': self.inventory_menu.loading,
                    'loaded_at_first_flip': self.inventory_menu.store is not None,
                }
            )
            + '\n',
            encoding='utf-8',
            newline='\n',
        )
        Clock.schedule_once(lambda dt: self.stop(), 0.2)


app = StartupProbe()
app.run()
assert (case / 'startup.json').exists()
