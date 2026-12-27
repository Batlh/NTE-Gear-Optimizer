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
    'test_stat_aliases_2d3.py',
    'test_phase2d3_worker.py',
)


def run():
    import pytest

    root = Path(__file__).resolve().parents[1]
    os.environ['PYTEST_DISABLE_PLUGIN_AUTOLOAD'] = '1'

    # The two original native-controller tests assert adoption/storage semantics,
    # not OS-thread behavior. Preserve their source and every assertion. Use the
    # same explicit deterministic test executor in CPython and WASM; real browser
    # Worker/IndexedDB cancellation and commit scheduling are separately exercised.
    # Evidence for WASM's actual thread failure: WEB_FAILURE_06, 7804004.
    from concurrent.futures import Future
    from unittest.mock import patch

    class InlineTestExecutor:
        def __init__(self, *, max_workers, thread_name_prefix):
            assert max_workers == 1 and thread_name_prefix == 'NTE-storage'

        def submit(self, action):
            result = Future()
            try:
                result.set_result(action())
            except BaseException as error:
                result.set_exception(error)
            return result

        def shutdown(self, wait=True):
            assert wait

    class Results:
        @pytest.hookimpl(wrapper=True)
        def pytest_runtest_call(self, item):
            if (
                item.originalname
                == 'test_review_take_only_part_preserves_totals_and_other_part'
            ):
                with patch(
                    'nte_gear_optimizer_app.persistence.ThreadPoolExecutor',
                    InlineTestExecutor,
                ):
                    return (yield)
            return (yield)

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
        'controller_test_scheduler': 'Two unchanged native-controller adoption assertions: deterministic inline test executor in BOTH references; no OS-thread claim. Real Worker/IndexedDB scheduling tested separately.',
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
