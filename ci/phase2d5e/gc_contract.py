"""Hosted real Windows runtime contract and 20-reload memory observations."""

from pathlib import Path
from copy import deepcopy
import json, os, sys, uuid

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
sys.path[:0] = ['src']
from nte_gear_optimizer_app.inventory_gc_checks import run_checks
from nte_gear_optimizer_app.inventory_canonical import seal
from nte_gear_optimizer_app.legacy_reference import load_extended_catalog

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=False)
records = json.loads(
    Path(
        'tests/fixtures/inventory_2c2b/INVENTAR_TEST_2000_SYNTHETISCH.json'
    ).read_bytes()
)['records']
for i in range(26):
    record = deepcopy(records[i])
    record['id'] = str(uuid.UUID(int=i + 1, version=4))
    records.append(seal(record))
result = run_checks(out, load_extended_catalog(), records)
samples = next(
    c['detail']['memory_readings']
    for c in result['cases']
    if c['test'] == 'E03_07_PAGE_AND_DATA_IDENTITY'
)
assert len(samples) == 20
change = samples[-1]['traced_current_bytes'] - samples[0]['traced_current_bytes']
result['functional_status'] = result['status']
result['performance_status'] = 'OPEN' if change > 0 else 'PASS'
result['cases'].append(
    {
        'test': 'E03_06_TWENTY_RELOAD_MEMORY_TREND',
        'status': result['performance_status'],
        'detail': {
            'growth_bytes': change,
            'readings': samples,
            'interpretation': 'Positive traced allocation growth includes observer/runtime effects. It is not proof of a leak; strict absence of ongoing growth is not demonstrated.',
        },
    }
)

(out / 'RESULT.json').write_text(
    json.dumps(result, indent=2) + '\n', encoding='utf-8', newline='\n'
)
assert result['status'] == 'PASS', result
