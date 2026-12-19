"""Order-scoped download integrity, run only on an isolated CI runner."""

import hashlib
import json
import os
from pathlib import Path
import sys

ROOTS = {
    'sdk': '~/.buildozer/android/platform/android-sdk',
    'ndk': '~/.buildozer/android/platform/android-ndk-r28c',
    'buildozer_downloads': '~/.buildozer/android/packages',
    'p4a_downloads': '.buildozer/android/platform/build-{abi}/packages',
    'gradle_distributions': '~/.gradle/wrapper/dists',
    'maven_files': '~/.gradle/caches/modules-2/files-2.1',
}


def inventory(abi):
    records = {}
    for label, template in ROOTS.items():
        root = Path(template.format(abi=abi)).expanduser()
        if not root.exists():
            continue
        for item in sorted(root.rglob('*')):
            name = label + '/' + item.relative_to(root).as_posix()
            if item.is_symlink():
                records[name] = {'symlink': os.readlink(item)}
            elif item.is_file():
                with item.open('rb') as stream:
                    records[name] = {
                        'sha256': hashlib.file_digest(stream, 'sha256').hexdigest()
                    }
    return records


def main():
    assert os.environ.get('GITHUB_ACTIONS') == 'true'
    assert os.environ.get('NTE_TEST_BUILD') == '1', 'Explicit test build required'
    scope = os.environ['NTE_CACHE_SCOPE']
    assert scope.startswith('nte-2C-3b-')
    abi = os.environ['NTE_ANDROID_ABI']
    assert abi in ('arm64-v8a', 'x86_64')
    path = Path('build/a10_cache_checksums.json')
    mode = sys.argv[1]
    if mode == 'verify':
        if os.environ.get('NTE_CACHE_HIT') != 'true':
            assert not path.exists(), 'Unexpected checksum manifest on cache miss'
            print('Cold order-scoped download cache; no earlier order restored.')
            return
        prior = json.loads(path.read_text(encoding='utf-8'))
        assert prior['scope'] == scope, ('Cached scope mismatch', prior['scope'], scope)
        assert prior['abi'] == abi, ('Cached ABI mismatch', prior['abi'], abi)
        actual = inventory(abi)
        assert actual == prior['records'], 'Cached download checksum/path mismatch'
        print('PASS cache SHA-256 verification:', len(actual), 'entries')
    elif mode == 'record':
        records = inventory(abi)
        assert records, 'No download files to checksum'
        path.parent.mkdir(parents=True, exist_ok=True)
        # This is generated CI output, not a repository or release artifact.
        with path.open('w', encoding='utf-8', newline='\n') as stream:
            json.dump(
                {'scope': scope, 'abi': abi, 'records': records}, stream, sort_keys=True
            )
            stream.write('\n')
        print('Recorded download-cache SHA-256:', len(records), 'entries')
    else:
        raise AssertionError('Unknown mode')


if __name__ == '__main__':
    main()
