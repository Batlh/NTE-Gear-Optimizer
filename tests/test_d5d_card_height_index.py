from random import Random
from nte_gear_optimizer_app.card_height_index import CardHeightIndex


def test_incremental_maximum_matches_full_scan_after_1000_changes():
    rng = Random(20270101)
    heights = {str(i): rng.randrange(140, 400) for i in range(2000)}
    index = CardHeightIndex()
    index.replace(heights)
    for _ in range(1000):
        identifier = str(rng.randrange(2000))
        height = rng.randrange(140, 500)
        heights[identifier] = height
        index.update({identifier: height})
        assert index.maximum() == max(heights.values())
        assert len(index.heap) <= 2 * len(index.counts) + 64


def test_removed_maximum_and_empty_replacement():
    index = CardHeightIndex()
    index.replace({'one': 200, 'two': 300})
    index.update({'two': 150})
    assert index.maximum() == 200
    index.replace({})
    assert index.maximum(144) == 144
