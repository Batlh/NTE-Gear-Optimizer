"""One hosted Windows job; alternating fresh processes, no result discarded."""

from pathlib import Path
import hashlib, json, os, statistics, subprocess, sys, zipfile

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
ROOT = Path.cwd()
OUT = ROOT / 'build/d5d_benchmark'
OUT.mkdir(parents=True, exist_ok=False)
DRIVER = ROOT / 'ci/phase2d5d/benchmark_windows.py'
refs = [
    (
        '2D4',
        'cf8fd552f448065930a90f0d54d99ca1c31d2cb9',
        '32CAFF8316B2C0E89975DEFB5F3654B805A921A07C3CF6ACC49EE54C526A41FE',
    ),
    (
        '2D5C',
        '396a8a80f60e4c0dce03d3fb29be451deccfc398',
        '3A028A979F360673DC0483C9F05406629639499A344F466FFBC772B6EB9AE581',
    ),
]
roots = {}
baseline_files = json.loads((ROOT / 'ci/phase2d5d/BASELINE_FILES.json').read_bytes())
alt = json.loads((ROOT / 'ci/phase2d5e/ALT_SOURCE_FILES.json').read_bytes())
baseline_files['ALT'] = {
    'files': alt['files'],
    'frozen_archive_sha256': '40F2C6F9FD49987D3F2F88049DFD1DF0ABA27E736D7F54D63FB819C2E1E3FD9F',
}
refs.append(('ALT', alt['commit'], baseline_files['ALT']['frozen_archive_sha256']))
for label, ref, expected in refs:
    raw = subprocess.check_output(['git', 'archive', '--format=zip', ref])
    p = OUT / label
    p.mkdir()
    z = OUT / (label + '.zip')
    z.write_bytes(raw)
    with zipfile.ZipFile(z) as archive:
        actual = {
            name: hashlib.sha256(archive.read(name)).hexdigest().upper()
            for name in archive.namelist()
            if not name.endswith('/')
        }
        bound = baseline_files[label]
        assert bound['frozen_archive_sha256'] == expected
        differences = [
            name
            for name in sorted(set(actual) | set(bound['files']))
            if actual.get(name) != bound['files'].get(name)
        ]
        proof = {
            'commit': ref,
            'actual_archive_sha256': hashlib.sha256(raw).hexdigest().upper(),
            'frozen_archive_sha256': expected,
            'container_equal': hashlib.sha256(raw).hexdigest().upper() == expected,
            'source_files_equal': not differences,
            'files': len(actual),
            'differences': differences,
            'git_version': subprocess.check_output(['git', '--version'])
            .decode()
            .strip(),
        }
        (OUT / (label + '_SOURCE_BINDING.json')).write_text(
            json.dumps(proof, indent=2) + '\n', encoding='utf-8', newline='\n'
        )
        assert not differences, proof
        archive.extractall(p)
    roots[label] = p
roots['CURRENT'] = ROOT
fixtures = OUT / 'fixtures'
subprocess.run(
    [
        sys.executable,
        str(ROOT / 'ci/phase2d5c/fixtures.py'),
        str(roots['2D4']),
        str(fixtures),
    ],
    check=True,
)
# Same synthetic uniform cards at 700 and 2000, without new game values.
sys.path.insert(0, str(ROOT / 'src'))
from copy import deepcopy
import uuid
from nte_gear_optimizer_app.inventory_canonical import seal

uniform = json.loads((fixtures / 'A.json').read_bytes())
base_uniform = list(uniform)
for index in range(700, 2000):
    row = deepcopy(base_uniform[index % 700])
    row['id'] = str(uuid.UUID(f'{index + 1:08x}-0000-4000-8000-000000000001'))
    uniform.append(seal(row))
(fixtures / 'E.json').write_text(
    json.dumps(uniform, sort_keys=True, separators=(',', ':')) + '\n',
    encoding='utf-8',
    newline='\n',
)
results = []


def run(label, round_index, mode):
    dest = OUT / f'{label}_{round_index}_{mode}'
    env = dict(
        os.environ,
        KIVY_GL_BACKEND='angle_sdl2',
        KIVY_NO_ARGS='1',
        NTE_D5D_SCALING='1' if label == 'CURRENT' else '0',
    )
    p = subprocess.run(
        [
            sys.executable,
            str(DRIVER),
            str(roots[label]),
            str(dest),
            str(fixtures),
            mode,
        ],
        cwd=roots[label],
        env=env,
        timeout=900,
    )
    result = {
        'label': label,
        'process': round_index,
        'mode': mode,
        'returncode': p.returncode,
        'file': str(dest.relative_to(OUT) / 'result.json'),
    }
    if (dest / 'result.json').exists():
        result['raw_sha256'] = (
            hashlib.sha256((dest / 'result.json').read_bytes()).hexdigest().upper()
        )
        result['result'] = json.loads((dest / 'result.json').read_bytes())
    results.append(result)
    (OUT / 'RUNS.json').write_text(
        json.dumps(
            [{k: v for k, v in row.items() if k != 'result'} for row in results],
            indent=2,
        )
        + '\n',
        encoding='utf-8',
        newline='\n',
    )
    assert p.returncode == 0, {k: v for k, v in result.items() if k != 'result'}


for i in range(5):
    order = ['2D4', '2D5C', 'ALT', 'CURRENT']
    order = order[i % 4 :] + order[: i % 4]
    for label in order:
        run(label, i, 'timed')
for label in roots:
    run(label, 0, 'pixels')
from itertools import product

groups = {}
for proc in results:
    if proc['mode'] != 'timed':
        continue
    per = {}
    for row in proc['result']['samples']:
        if row['warmup']:
            continue
        key = (row['group'], row['position'], row['action'])
        per.setdefault(key, []).append(row['after_release_ms'])
    for key, values in per.items():
        groups.setdefault((proc['label'], key), {})[proc['process']] = (
            statistics.median(values)
        )
summary = []
for (label, key), values in groups.items():
    if label != 'CURRENT' or key[0] == 'E':
        continue
    ratios = [values[i] / groups[('2D4', key)][i] for i in range(5)]
    bootstrap = sorted(
        statistics.median(sample) for sample in product(ratios, repeat=5)
    )
    low, high = (
        bootstrap[int(0.025 * len(bootstrap))],
        bootstrap[int(0.975 * len(bootstrap))],
    )
    median = statistics.median(ratios)
    summary.append(
        {
            'group': key[0],
            'position': key[1],
            'action': key[2],
            'round_ratios': ratios,
            'median_ratio': median,
            'bootstrap95_low': low,
            'bootstrap95_high': high,
            'status': 'PASS' if median <= 1 and high <= 1.05 else 'OPEN',
        }
    )


# Additional baselines are reported with the same pairing and confidence rule.
additional = []
for baseline in ('2D5C', 'ALT'):
    for (label, key), values in groups.items():
        if label != 'CURRENT' or key[0] == 'E':
            continue
        ratios = [values[i] / groups[(baseline, key)][i] for i in range(5)]
        boot = sorted(statistics.median(v) for v in product(ratios, repeat=5))
        median = statistics.median(ratios)
        high = boot[int(0.975 * len(boot))]
        additional.append(
            {
                'baseline': baseline,
                'group': key[0],
                'position': key[1],
                'action': key[2],
                'round_ratios': ratios,
                'median_ratio': median,
                'bootstrap95_low': boot[int(0.025 * len(boot))],
                'bootstrap95_high': high,
                'status': 'PASS' if median <= 1 and high <= 1.05 else 'OPEN',
            }
        )
(OUT / 'ADDITIONAL_BASELINES.json').write_text(
    json.dumps(additional, indent=2) + '\n', encoding='utf-8', newline='\n'
)


def combined_sections(sample):
    spans = sorted(
        (r['start'], r['end'])
        for r in sample['spans']
        if r['section'] in ('card_preparation', 'height_and_geometry', 'row_fill')
    )
    total = 0
    left = right = None
    for start, end in spans:
        if right is None:
            left, right = start, end
        elif start <= right:
            right = max(right, end)
        else:
            total += right - left
            left, right = start, end
    return (total + (right - left if right is not None else 0)) * 1000


costs = {}
for proc in results:
    if proc['label'] != 'CURRENT' or proc['mode'] != 'timed':
        continue
    per = {}
    for row in proc['result']['samples']:
        if not row['warmup'] and row['group'] in ('A', 'E'):
            per.setdefault((row['group'], row['position'], row['action']), []).append(
                combined_sections(row)
            )
    for key, values in per.items():
        costs.setdefault(key, {})[proc['process']] = statistics.median(values)
scaling = []
for position in (0, 350):
    for action in ('place', 'remove'):
        ratios = [
            costs[('E', position, action)][i] / costs[('A', position, action)][i]
            for i in range(5)
        ]
        scaling.append(
            {
                'position': position,
                'action': action,
                'round_ratios': ratios,
                'median_ratio': statistics.median(ratios),
                'status': 'PASS' if statistics.median(ratios) <= 1.2 else 'OPEN',
                'method': 'Union of card/height/row spans, no nested double counting',
            }
        )
(OUT / 'SUMMARY.json').write_text(
    json.dumps(
        {
            'summary': summary,
            'scaling': scaling,
            'method': 'Paired five-process ratios; exact bootstrap distribution of five round ratios; no outliers removed',
            'scope': 'Window output proxy; not physical display latency',
        },
        indent=2,
    )
    + '\n',
    encoding='utf-8',
    newline='\n',
)

# Same-runner UI pipeline, five alternating fresh processes per source.
menu = []
for round_index in range(5):
    order = ['2D5C', 'CURRENT'] if round_index % 2 == 0 else ['CURRENT', '2D5C']
    for label in order:
        destination = OUT / f'menu_{label}_{round_index}'
        subprocess.run(
            [
                sys.executable,
                str(ROOT / 'ci/phase2d5d/menu_windows.py'),
                str(roots[label]),
                str(destination),
            ],
            cwd=roots[label],
            env=dict(os.environ, KIVY_GL_BACKEND='angle_sdl2', KIVY_NO_ARGS='1'),
            check=True,
            timeout=180,
        )
        row = json.loads((destination / 'RESULT.json').read_bytes())
        menu.append({'source': label, 'round': round_index, **row})
        (OUT / 'MENU_PIPELINE_RAW.json').write_text(
            json.dumps(menu, indent=2) + '\n', encoding='utf-8', newline='\n'
        )
menu_summary = []
for field in ('load_ms', 'load_end_to_output_ms'):
    ratios = []
    for i in range(5):
        pair = {r['source']: r['measurement'][field] for r in menu if r['round'] == i}
        ratios.append(pair['CURRENT'] / pair['2D5C'])
    menu_summary.append(
        {
            'section': field,
            'paired_ratios': ratios,
            'median_ratio': statistics.median(ratios),
        }
    )
(OUT / 'MENU_PIPELINE_SUMMARY.json').write_text(
    json.dumps(
        {
            'rows': menu_summary,
            'source_scope': 'Same exact shared driver, hash-bound frozen 5c and current source, 2026 synthetic records, identical visible menu',
        },
        indent=2,
    )
    + '\n',
    encoding='utf-8',
    newline='\n',
)
