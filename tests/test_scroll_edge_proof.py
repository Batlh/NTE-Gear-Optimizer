"""A bound may prove a native subpixel edge, never hide an interior failure."""

import importlib.util
from pathlib import Path
import pytest

P = Path(__file__).parents[1] / 'tools/scroll_edge_proof.py'
S = importlib.util.spec_from_file_location('edge_proof', P)
M = importlib.util.module_from_spec(S)
S.loader.exec_module(M)


def test_trace_bound_is_conservative_and_only_tightens():
    # Synthetic geometry: extent 1000, missing first motion 10, sampled 90.
    bound = M.extend_bound(None, 0.5, 0.6, 90, 20)
    assert bound > 1000
    assert M.extend_bound(bound, 0.6, 0.7, 95, 40) == bound
    assert M.native_pixel_edge(0.9999, 1, bound, 1, True)
    assert M.native_pixel_edge(0.99, 1, bound, 1, True) is None


@pytest.mark.parametrize(
    'position,extent,measured,native',
    [
        (0.9999, None, 1, True),
        (0.9999, 1000, 0, True),
        (0.9999, 1000, 1, False),
        (0.999, 1000, 1, True),
        (0.9995, 1000, 1, True),
        (float('nan'), 1000, 1, True),
        (0.9999, float('inf'), 1, True),
    ],
)
def test_unproven_or_visible_interior_edge_is_rejected(
    position, extent, measured, native
):
    assert M.native_pixel_edge(position, 1, extent, measured, native) is None


def test_bad_or_layout_changing_samples_do_not_create_bounds():
    assert M.extend_bound(None, 1, 0.9, 10, 20, layout_calls=1) is None
    assert M.extend_bound(None, 1, 1, 10, 20) is None
    assert M.extend_bound(None, 1, 0.9, -1, 20) is None
    assert M.extend_bound(None, 1, 0.9, 10, float('nan')) is None
    assert M.native_pixel_edge(1, 1, None, 0, False)['status'] == 'EXACT_EDGE'


def test_reproduced_quantized_avd_position_needs_no_additional_interior_swipe():
    # Bound from immutable CI trace 18056379797, computed independently from
    # distance + touch maximum + one-pixel/serialization allowance.
    bound = M.extend_bound(
        None, 0.32983880992831394, 0.39630381635105455, 353.794, 383.13
    )
    assert 11087 < bound < 11110
    proof = M.native_pixel_edge(0.9999585629635769, 1, bound, 1, True)
    assert proof and proof['remaining_upper_window_px'] < 0.5
    assert M.native_pixel_edge(0.9999, 1, bound, 1, True) is None
