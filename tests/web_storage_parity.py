"""Run unchanged pure-Python native storage tests in CPython and real Worker.

Native Kivy viewport/thread-I/O tests stay in the native matrix; their browser
I/O replacements (IndexedDB and worker cancellation) are exercised by Playwright.
"""

from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import os
from pathlib import Path
import sys

MODULES = (
    'test_c1_storage.py',
    'test_c2_comparison_storage.py',
    'test_c2_inventory_codec.py',
    'test_c2_inventory_store.py',
    'test_c2_inventory_schema_parity.py',
    'test_c2_inventory_rule_boundaries.py',
    'test_c2_inventory_integer_boundary.py',
    'test_c2_inventory_draft.py',
    'test_c2_inventory_adapter.py',
    'test_c3b_import_reuse.py',
    'test_web_storage.py',
    'test_web_2b2_contract.py',
)


def run():
    import pytest

    root = Path(__file__).resolve().parents[1]
    os.environ['PYTEST_DISABLE_PLUGIN_AUTOLOAD'] = '1'

    class Results:
        def __init__(self):
            self.passed = []
            self.failed = []
            self.skipped = []

        def pytest_runtest_logreport(self, report):
            if report.passed and report.when == 'call':
                self.passed.append(report.nodeid)
            if report.failed:
                self.failed.append(
                    {
                        'test': report.nodeid,
                        'when': report.when,
                        'reason': str(report.longrepr),
                    }
                )
            if report.skipped:
                self.skipped.append(report.nodeid)

    result = Results()
    log = StringIO()
    args = [
        '-q',
        '--capture=sys',
        '-p',
        'no:cacheprovider',
        '--rootdir=' + str(root),
        *map(lambda n: str(root / 'tests' / n), MODULES),
    ]
    with redirect_stdout(log), redirect_stderr(log):
        exit_code = pytest.main(args, plugins=[result])
    return {
        'exit_code': int(exit_code),
        'passed': sorted(result.passed),
        'failed': result.failed,
        'skipped': result.skipped,
        'diagnostic': log.getvalue() if exit_code else None,
    }


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(root / 'src'), str(root / 'web')]
    from nte_gear_optimizer_app.inventory_canonical import canonical

    result = run()
    Path(sys.argv[1]).write_bytes(canonical(result))
    print(
        {
            'exit_code': result['exit_code'],
            'passed': len(result['passed']),
            'failed': len(result['failed']),
            'skipped': len(result['skipped']),
        }
    )
    if result['exit_code']:
        print(result['diagnostic'])
    raise SystemExit(result['exit_code'])
