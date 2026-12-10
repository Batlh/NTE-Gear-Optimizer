"""Pinned Buildozer 1.6 SDK bootstrap, restricted to this CI debug build."""

from importlib.metadata import version
import hashlib
import json
import os
from pathlib import Path
import subprocess


def configured_spec(source):
    assert source.count('[buildozer]') == 1
    assert 'android.skip_update' not in source
    return source.replace('[buildozer]', 'android.skip_update = True\n\n[buildozer]')


def main():
    assert os.environ.get('GITHUB_ACTIONS') == 'true'
    assert os.environ.get('NTE_RELEASE_BUILD', '0') != '1'
    assert version('buildozer') == '1.6.0'
    from buildozer import Buildozer

    # Pinned implementation: bootstrap its own SDK tools, then request exact
    # stable packages. Never let packaging.Version rewrite a preview package ID.
    build = Buildozer()
    build.set_target('android')
    build.target._install_android_sdk()
    packages = ['platform-tools', 'build-tools;35.0.0', 'platforms;android-35']
    build.target._android_update_sdk(*packages)
    sdk = Path(build.target.android_sdk_dir)
    tools = sdk / 'build-tools/35.0.0'
    assert (tools / 'aidl').is_file() and (tools / 'aapt2').is_file()
    assert (sdk / 'platforms/android-35/android.jar').is_file()
    assert {p.name for p in (sdk / 'build-tools').iterdir() if p.is_dir()} == {
        '35.0.0'
    }, 'Unexpected SDK build-tools outside pin'
    path = Path('buildozer.spec')
    before = path.read_bytes()
    after = configured_spec(before.decode('utf-8')).encode('utf-8')
    with path.open('wb') as stream:
        stream.write(after)
    record = {
        'buildozer': version('buildozer'),
        'packages': packages,
        'build_tools': '35.0.0',
        'source_commit': os.environ['GITHUB_SHA'],
        'generated_spec_before_sha256': hashlib.sha256(before).hexdigest(),
        'generated_spec_after_sha256': hashlib.sha256(after).hexdigest(),
        'generated_change': 'android.skip_update=True only; tracked repository spec is unchanged',
        'aidl_sha256': hashlib.sha256((tools / 'aidl').read_bytes()).hexdigest(),
        'aapt2_sha256': hashlib.sha256((tools / 'aapt2').read_bytes()).hexdigest(),
        'scope': 'Exact stable SDK packages replace invalid Buildozer auto-selection of 38.0.0rc1. SDK manager verifies downloaded package archives. No app/runtime source changes.',
    }
    out = Path('build/a10_sdk_preflight.json')
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(record, stream, indent=2)
        stream.write('\n')
    subprocess.run([str(tools / 'aapt2'), 'version'], check=True)
    print(json.dumps(record))


if __name__ == '__main__':
    main()
