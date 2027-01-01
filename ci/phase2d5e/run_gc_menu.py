"""Paired fresh processes; same observer bytes for 5c, ALT and current."""

from pathlib import Path
import hashlib, io, json, os, random, statistics, subprocess, sys, zipfile

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
ROOT = Path.cwd()
OUT = ROOT / sys.argv[1]
ROUNDS = int(sys.argv[2])
COUNT = int(sys.argv[3]) if len(sys.argv) > 3 else 2026
OUT.mkdir(parents=True, exist_ok=False)
old = json.loads((ROOT / 'ci/phase2d5d/BASELINE_FILES.json').read_bytes())['2D5C']
alt = json.loads((ROOT / 'ci/phase2d5e/ALT_SOURCE_FILES.json').read_bytes())
sources = {}
for label, ref, files in [
    ('2D5C', '396a8a80f60e4c0dce03d3fb29be451deccfc398', old['files']),
    ('ALT', alt['commit'], alt['files']),
]:
    raw = subprocess.check_output(['git', 'archive', '--format=zip', ref])
    dest = OUT / label
    dest.mkdir()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        measured = {
            name: hashlib.sha256(z.read(name)).hexdigest().upper()
            for name in z.namelist()
            if not name.endswith('/')
        }
        assert measured == files
        for name in z.namelist():
            path = dest / name
            assert path.resolve().is_relative_to(dest.resolve())
            if not name.endswith('/'):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(z.read(name))
    sources[label] = dest
sources['NEW'] = ROOT
rows = []
for round_index in range(ROUNDS):
    labels = ['2D5C', 'ALT', 'NEW']
    labels = labels[round_index % 3 :] + labels[: round_index % 3]
    for label in labels:
        target = OUT / f'{round_index:02}_{label}'
        run = subprocess.run(
            [
                sys.executable,
                str(ROOT / 'ci/phase2d5e/gc_menu_windows.py'),
                str(sources[label]),
                str(target),
                str(COUNT),
            ],
            cwd=sources[label],
            timeout=300,
        )
        result = json.loads((target / 'RESULT.json').read_bytes())
        row = {
            'round': round_index,
            'source': label,
            'returncode': run.returncode,
            'result': result,
        }
        rows.append(row)
        (OUT / 'RAW.json').write_text(
            json.dumps(rows, indent=2) + '\n', encoding='utf-8', newline='\n'
        )
        assert run.returncode == 0 and result['status'] == 'PASS', row
        print(
            round_index,
            label,
            result['measurement']['release_to_output_ms'],
            flush=True,
        )
summary = []
for label in ['ALT', 'NEW']:
    ratios = []
    memory = []
    for index in range(ROUNDS):
        measurements = {
            r['source']: r['result']['measurement'] for r in rows if r['round'] == index
        }
        ratios.append(
            measurements[label]['release_to_output_ms']
            / measurements['2D5C']['release_to_output_ms']
        )
        if label == 'NEW':
            memory.append(
                measurements['NEW']['memory']['peak_working_set_bytes']
                / measurements['ALT']['memory']['peak_working_set_bytes']
            )
    rng = random.Random(205503)
    bootstrap = sorted(
        statistics.median(rng.choices(ratios, k=len(ratios))) for _ in range(10000)
    )
    summary.append(
        {
            'source': label,
            'paired_ratios': ratios,
            'median_ratio': statistics.median(ratios),
            'ci95': [bootstrap[250], bootstrap[9750]],
            'memory_ratios_to_ALT': memory,
            'target': 'PASS'
            if ROUNDS >= 11 and statistics.median(ratios) <= 0.75
            else 'OPEN',
            'F02_every_round_at_most_070': 'PASS'
            if all(v <= 0.70 for v in ratios)
            else 'OPEN',
            'memory_target': 'PASS' if not memory or max(memory) <= 1.05 else 'OPEN',
        }
    )
proof = {
    'rounds': ROUNDS,
    'count': COUNT,
    'minimum_final_rounds': 11,
    'driver_sha256': hashlib.sha256(
        (ROOT / 'ci/phase2d5e/gc_menu_windows.py').read_bytes()
    )
    .hexdigest()
    .upper(),
    'all_source_file_bytes_bound': True,
    'summary': summary,
    'endpoint': 'Emitted OS release to first complete menu Window.on_flip, not physical display timing',
}
(OUT / 'SUMMARY.json').write_text(
    json.dumps(proof, indent=2) + '\n', encoding='utf-8', newline='\n'
)
print(proof)
