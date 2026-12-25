"""Run contractual native transfer cases unchanged in CPython and Pyodide."""

from pathlib import Path
import tempfile
import pytest
import test_console_2d2_transfer as T


def run():
    cases = []
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        for name in [
            'test_native_format_byte_equality_current_plan_and_noop',
            'test_duplicate_ids_same_and_changed_copy_without_overwrite',
            'test_partial_invalid_and_geometry_not_gated_modified',
            'test_file_limits_export_split_and_manual_creation_unlimited',
            'test_import_missing_changed_unknown_keeps_current_values',
            'test_import_overlap_and_blocked_cells_are_preserved_with_warning',
        ]:
            path = root / name
            path.mkdir()
            getattr(T, name)(path)
            cases.append(name)
        for count, accepted in [(999, False), (998, True)]:
            path = root / str(count)
            path.mkdir()
            T.test_total_cap_atomic(path, count, accepted)
            cases.append('total_cap_' + str(count))
        for kind, version, match in [
            ('NTE_INVENTORY', 1, 'Inventar'),
            ('NTE_COMPARISONS', 3, 'Vergleiche'),
            ('NTE_CONSOLE_PLANS', 2, 'aktualisieren'),
        ]:
            path = root / kind
            path.mkdir()
            T.test_wrong_type_and_future_version(path, kind, version, match)
            cases.append('reject_' + kind)
        path = root / 'rollback'
        path.mkdir()
        with pytest.MonkeyPatch.context() as monkeypatch:
            T.test_failure_rolls_memory_back_and_current_stays(path, monkeypatch)
        cases.append('atomic_rollback')
    return {'passed': len(cases), 'cases': sorted(cases)}
