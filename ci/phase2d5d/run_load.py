"""Paired same-runner, fresh-process restart comparison against hash-bound 5c."""

from pathlib import Path
import hashlib, json, os, statistics, subprocess, sys, zipfile

assert os.environ.get('GITHUB_ACTIONS') == 'true'
root = Path.cwd()
out = root / 'build/d5d_load'
out.mkdir(parents=True, exist_ok=False)
old = out / 'source_5c'
old.mkdir()
bound = json.loads((root / 'ci/phase2d5d/BASELINE_FILES.json').read_bytes())['2D5C']
raw = subprocess.check_output(
    ['git', 'archive', '--format=zip', '396a8a80f60e4c0dce03d3fb29be451deccfc398']
)
archive = out / 'source_5c.zip'
archive.write_bytes(raw)
with zipfile.ZipFile(archive) as z:
    actual = {
        n: hashlib.sha256(z.read(n)).hexdigest().upper()
        for n in z.namelist()
        if not n.endswith('/')
    }
    assert actual == bound['files']
    z.extractall(old)
rows = []
for count in (0, 1, 700, 2000, 2026):
    for referenced in (False, True) if count == 2026 else (False,):
        for round_index in range(5):
            labels = (
                ['2D5C', 'CURRENT'] if round_index % 2 == 0 else ['CURRENT', '2D5C']
            )
            for label in labels:
                source = old if label == '2D5C' else root
                directory = out / f'{label}_{count}_{int(referenced)}'
                result = subprocess.check_output(
                    [
                        sys.executable,
                        str(root / 'ci/phase2d5d/load_probe.py'),
                        str(source),
                        str(directory),
                        str(count),
                        str(int(referenced)),
                    ],
                    text=True,
                    encoding='utf-8',
                )
                row = {'source': label, 'round': round_index, **json.loads(result)}
                rows.append(row)
                (out / 'RAW.json').write_text(
                    json.dumps(rows, indent=2) + '\n', encoding='utf-8', newline='\n'
                )
summary = []
for count, reference in sorted(set((r['count'], r['referenced']) for r in rows)):
    ratios = []
    for i in range(5):
        pair = {
            r['source']: statistics.median(r['load_ms'])
            for r in rows
            if r['count'] == count and r['referenced'] == reference and r['round'] == i
        }
        ratios.append(pair['CURRENT'] / pair['2D5C'])
    summary.append(
        {
            'count': count,
            'referenced': reference,
            'paired_ratios': ratios,
            'median_ratio': statistics.median(ratios),
            'speed_goal': 'PASS' if max(ratios) <= 0.7 else 'OPEN',
            'round_status': ['PASS' if ratio <= 0.7 else 'OPEN' for ratio in ratios],
            'strict_goal_rule': 'Every paired round <=0.70; median reported separately, no outliers removed',
            'functional': 'PASS',
        }
    )
(out / 'SUMMARY.json').write_text(
    json.dumps(
        {
            'binding': bound['frozen_archive_sha256'],
            'source_files_equal': True,
            'rows': summary,
        },
        indent=2,
    )
    + '\n',
    encoding='utf-8',
    newline='\n',
)
print(json.dumps(summary))
