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
results = []


def run(label, round_index, mode):
    dest = OUT / f'{label}_{round_index}_{mode}'
    env = dict(os.environ, KIVY_GL_BACKEND='angle_sdl2', KIVY_NO_ARGS='1')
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
        result['result'] = json.loads((dest / 'result.json').read_bytes())
    results.append(result)
    (OUT / 'RUNS.json').write_text(
        json.dumps(results, indent=2) + '\n', encoding='utf-8', newline='\n'
    )
    assert p.returncode == 0, {k: v for k, v in result.items() if k != 'result'}


for i in range(5):
    order=['2D4','2D5C','CURRENT'];order=order[i%3:]+order[:i%3]
    for label in order:run(label,i,'timed')
for label in roots:run(label,0,'pixels')
from itertools import product
groups={}
for proc in results:
    if proc['mode']!='timed':continue
    per={}
    for row in proc['result']['samples']:
        if row['warmup']:continue
        key=(row['group'],row['position'],row['action'])
        per.setdefault(key,[]).append(row['after_release_ms'])
    for key,values in per.items():groups.setdefault((proc['label'],key),{})[proc['process']]=statistics.median(values)
summary=[]
for (label,key),values in groups.items():
    if label!='CURRENT':continue
    ratios=[values[i]/groups[('2D4',key)][i] for i in range(5)]
    bootstrap=sorted(statistics.median(sample) for sample in product(ratios,repeat=5))
    low,high=bootstrap[int(.025*len(bootstrap))],bootstrap[int(.975*len(bootstrap))]
    median=statistics.median(ratios)
    summary.append({'group':key[0],'position':key[1],'action':key[2],'round_ratios':ratios,'median_ratio':median,'bootstrap95_low':low,'bootstrap95_high':high,'status':'PASS' if median<=1 and high<=1.05 else 'OPEN'})
(OUT/'SUMMARY.json').write_text(json.dumps({'summary':summary,'method':'Paired five-process ratios; exact bootstrap distribution of five round ratios; no outliers removed','scope':'Window output proxy; not physical display latency'},indent=2)+'\n',encoding='utf-8',newline='\n')
