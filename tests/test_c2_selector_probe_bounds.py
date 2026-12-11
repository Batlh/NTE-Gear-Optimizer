"""Large diagnostic summaries keep exact counts without flooding logcat."""

from types import SimpleNamespace
import pytest
from nte_gear_optimizer_app.selector_probe_bounds import selector_probe_view
from nte_gear_optimizer_app.probe_protocol import encode_probe, decode_probe


def test_complete_normal_selector_contract_is_preserved_at_2000():
    original = [
        {'id': str(i), 'name': 'Stück ' + str(i), 'rect': None} for i in range(2000)
    ]
    observation = selector_probe_view(2000, lambda: original, [], lambda w: None)
    assert observation['rows'] is original and observation['rows_complete'] is True
    assert (
        observation['entry_count'] == 2000
        and observation['rows_scope'] == 'ALL_ENTRIES'
    )


def test_real_34000_row_summary_observes_actual_rendered_rows_and_roundtrips():
    widgets = [
        SimpleNamespace(uid=100 + i, option_index=200 + i, bounds=[0, i * 88, 800, 88])
        for i in range(9)
    ]
    rendered = [
        ('id-' + str(i), 'Ergebnis äöü – ' + str(i), w) for i, w in enumerate(widgets)
    ]

    def forbidden_full_walk():
        raise AssertionError('Must not construct 34000 offscreen diagnostic rows')

    observation = selector_probe_view(
        34000, forbidden_full_walk, rendered, lambda w: w.bounds
    )
    assert observation['entry_count'] == 34000 and observation['rows_complete'] is False
    assert (
        len(observation['rows']) == 9
        and observation['rows_scope'] == 'RENDERED_ROWS_ONLY_LARGE_SELECTOR'
    )
    assert [(row['id'], row['index'], row['rect']) for row in observation['rows']] == [
        (key, w.option_index, w.bounds) for key, name, w in rendered
    ]
    state = {'inventory': {'record_count': 2002}, 'modal': observation}
    lines = encode_probe(state, 464)
    assert len(lines) <= 256 and decode_probe('\n'.join(lines)) == state


def test_large_list_observation_does_not_weaken_transport_guard():
    observation = selector_probe_view(2001, lambda: [], [], lambda w: None)
    assert observation['entry_count'] == 2001 and observation['rows'] == []
    assert observation['rows_complete'] is False
    with pytest.raises(ValueError, match='Invalid CI observation chunk header'):
        decode_probe('NTE_CI_CHUNK=464:0:312:' + 'a' * 64 + ':AAAA')
