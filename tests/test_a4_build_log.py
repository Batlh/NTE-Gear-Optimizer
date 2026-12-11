import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    'a4_build', Path(__file__).resolve().parents[1] / 'tools/a4_run_android_build.py'
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_credential_related_lines_are_not_saved_in_tail():
    for line in [
        'TOKEN=fixture_not_a_real_credential',
        'password: fixture_not_a_real_credential',
        'Authorization: fixture',
    ]:
        assert 'fixture' not in module.safe_line(line)
    assert (
        module.safe_line('compiler: missing libfixture\n')
        == 'compiler: missing libfixture\n'
    )
    assert len(module.safe_line('a' * 5000)) < 4050


def test_remote_terminal_controls_are_removed_before_artifact_output():
    assert (
        module.safe_line('\x1b[31mcompiler: fixture\x1b[0m\n') == 'compiler: fixture\n'
    )
    assert '\x1b' not in module.safe_line('\x1b]0;fixture\x07')


def test_signing_material_names_are_redacted():
    for line in (
        'SIGNING_STORE_B64=fixture',
        'KEYSTORE=fixture',
        'PRIVATE_KEY=fixture',
    ):
        assert 'fixture' not in module.safe_line(line)


def test_primary_failure_survives_late_environment_dump(tmp_path, monkeypatch, capsys):
    import gzip
    import io
    import json

    class Process:
        stdout = io.StringIO(
            'start\ncompiler: error: missing libfixture\n'
            + 'export PWD=runner\n' * 1000
            + 'SIGNING_STORE_B64=private-fixture\n'
        )

        def wait(self):
            return 1

    monkeypatch.setenv('GITHUB_ACTIONS', 'true')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(module.subprocess, 'Popen', lambda *a, **k: Process())
    assert module.main() == 1
    data = gzip.decompress(
        (tmp_path / 'build/android_build_redacted.log.gz').read_bytes()
    ).decode('utf-8')
    assert 'missing libfixture' in data and 'private-fixture' not in data
    primary = (tmp_path / 'build/android_build_primary_errors.txt').read_text(
        encoding='utf-8'
    )
    assert 'missing libfixture' in primary and 'private-fixture' not in primary
    assert 'private-fixture' not in capsys.readouterr().out
    report = json.loads(
        (tmp_path / 'build/android_build_diagnostic.json').read_text(encoding='utf-8')
    )
    assert report['exit_code'] == 1 and report['redacted_log_truncated'] is False
    assert report['error_context_count'] >= 1
