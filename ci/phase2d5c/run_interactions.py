"""Same hosted Windows job for frozen/current equal swipes and filter probes."""

from pathlib import Path
import json, os, statistics, subprocess, sys

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
source = Path(__file__).with_name('run_benchmark.py')
prefix = source.read_text(encoding='utf-8').split('\nresults = []')[0]
prefix = prefix.replace('build/d5c_benchmark', 'build/d5c_interactions')
ns = {'__file__': str(source), '__name__': '_d5c_roots'}
exec(compile(prefix, str(source), 'exec'), ns)
ROOT, OUT, roots, fixtures = (ns[k] for k in ('ROOT', 'OUT', 'roots', 'fixtures'))
runs = []


def run(label, repeat, kind, *args):
    dest = OUT / ('_'.join([label, str(repeat), kind, *args]))
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / 'ci/phase2d5c' / f'{kind}_windows.py'),
            str(roots[label]),
            str(dest),
            str(fixtures),
            *args,
        ],
        cwd=roots[label],
        env=dict(os.environ, KIVY_GL_BACKEND='angle_sdl2', KIVY_NO_ARGS='1'),
        timeout=600,
    )
    row = {
        'label': label,
        'process': repeat,
        'kind': kind,
        'args': args,
        'returncode': proc.returncode,
        'file': str(dest.relative_to(OUT) / 'result.json'),
    }
    if (dest / 'result.json').exists():
        row['result'] = json.loads((dest / 'result.json').read_bytes())
    runs.append(row)
    (OUT / 'RUNS.json').write_text(
        json.dumps(runs, indent=2) + '\n', encoding='utf-8', newline='\n'
    )
    assert proc.returncode == 0, {k: v for k, v in row.items() if k != 'result'}


for repeat in range(3):
    order = list(roots)
    order = order[repeat:] + order[:repeat]
    if '--filters-only' not in sys.argv:
        for label in order:
            run(label, repeat, 'scroll')
    if '--scroll-only' not in sys.argv:
        for label in ('2D5B', 'CURRENT'):
            for view in ('inventory', 'console'):
                for prep in ('normal', 'paused'):
                    run(label, repeat, 'filter', view, prep)

scroll = {}
filters = {}
for process in runs:
    label = process['label']
    if process['kind'] == 'scroll':
        groups = {}
        for g in process['result']['scroll_samples']:
            if g['warmup']:
                continue
            for phase in ('finger', 'inertia'):
                frames = [r for r in g['frames'] if r['phase'] == phase]
                moved = [
                    (b['t'] - a['t']) * 1000
                    for a, b in zip(frames, frames[1:])
                    if abs(b['offset'] - a['offset']) >= 1 and b['t'] > a['t']
                ]
                key = (g['group'], g['position'], phase)
                if moved:
                    groups.setdefault(key, []).append(1000 / statistics.mean(moved))
            key = (g['group'], g['position'], 'finger_distance')
            ff = [r for r in g['frames'] if r['phase'] == 'finger']
            if len(ff) >= 2:
                groups.setdefault(key, []).append(ff[-1]['offset'] - ff[0]['offset'])
            groups.setdefault((g['group'], g['position'], 'input_distance'), []).append(
                g['requested_distance_px']
            )
            fill = [
                (v['end'] - v['start']) * 1000
                for v in g['sections']
                if v['section'] == 'row_fill'
            ]
            if fill:
                groups.setdefault(
                    (g['group'], g['position'], 'row_fill_ms'), []
                ).append(statistics.median(fill))
        for key, values in groups.items():
            scroll.setdefault((label, *key), []).append(statistics.median(values))
    else:
        for row in process['result']['filters']:
            key = (label, *process['args'], row['type'])
            filters.setdefault(key, []).append(row['output_ms'])
summary = []
for key, values in scroll.items():
    label, group, pos, metric = key
    reference = statistics.median(
        scroll.get(('2D4', group, pos, metric), [float('nan')])
    )
    value = statistics.median(values)
    ratio = value / reference if reference else None
    status = 'MEASURED'
    if metric in ('finger', 'inertia'):
        status = 'PASS' if ratio >= 0.97 else 'OPEN'
    if metric in ('finger_distance', 'input_distance'):
        status = 'PASS' if 0.97 <= ratio <= 1.03 else 'OPEN'
    summary.append(
        {
            'label': label,
            'group': group,
            'position': pos,
            'metric': metric,
            'process_medians': values,
            'median': value,
            'ratio_to_2D4': ratio,
            'status': status,
        }
    )
filter_summary = [
    {
        'label': k[0],
        'view': k[1],
        'preparation': k[2],
        'type': k[3],
        'process_ms': v,
        'median_ms': statistics.median(v),
        'status': 'MEASURED_NOT_YET_TARGET_COMPARED',
    }
    for k, v in filters.items()
]
(OUT / 'SUMMARY.json').write_text(
    json.dumps(
        {
            'scroll': summary,
            'filters': filter_summary,
            'scope': 'Same-job OS-pointer/GL-output proxy; no physical display time',
            'no_runs_discarded': True,
        },
        indent=2,
    )
    + '\n',
    encoding='utf-8',
    newline='\n',
)
