"""CI fixture identity, independent of changed visible inventory card wording."""

import hashlib
import json


def shape_name(row, directory, shapes):
    base = directory / 'inventory'
    pointer = json.loads((base / 'inventory.json').read_bytes())
    generation = base / 'commits' / pointer['commit_id']
    raw = (generation / 'metadata.json').read_bytes()
    assert hashlib.sha256(raw).hexdigest() == pointer['metadata_sha256']
    metadata = json.loads(raw)
    for index, page in enumerate(metadata['pages']):
        raw = (generation / f'part_{index + 1:06d}.json').read_bytes()
        assert hashlib.sha256(raw).hexdigest() == page['sha256']
        for record in json.loads(raw)['records']:
            if record['id'] == row['id']:
                assert record['record_type'] == 'MODULE'
                return shapes[record['native_shape_id']['value']]['name']
    raise AssertionError('Visible CI row is absent from the source-bound fixture')
