"""Strict identification of the existing two diagnostic report contracts."""

import json


def validate_report(raw, mode, forbidden_names=()):
    assert mode in ('SHORT', 'FULL')
    text = raw.decode('utf-8') if isinstance(raw, bytes) else raw
    payload = json.loads(text.split('\n--- NTE_DEBUG_JSON ---\n', 1)[1])
    assert payload['format'] == 'NTE_DEBUG_V1'
    assert isinstance(payload['device'], dict)
    assert isinstance(payload['state'], dict)
    assert isinstance(payload['events'], list)
    assert all(isinstance(row, dict) for row in payload['events'])
    assert isinstance(payload['storage_failed'], bool)
    if mode == 'SHORT':
        assert text.startswith('NTE Gear Optimizer – Kurzbericht\n')
        assert payload['report_mode'] == 'SHORT'
        assert isinstance(payload['retained_events_before_shortening'], int)
        assert payload['retained_events_before_shortening'] >= len(payload['events'])
    else:
        assert text.startswith('NTE Gear Optimizer – Debugbericht\n')
        assert 'report_mode' not in payload
        assert 'retained_events_before_shortening' not in payload
        assert 'Ablauf (älteste Einträge zuerst):' in text
    assert all(name not in text for name in forbidden_names)
    return payload
