"""Bounded display-only memoization; a full visible-content key is mandatory."""

from collections import OrderedDict


class DisplayMemo:
    def __init__(self, limit=4096):
        self.limit = limit
        self.values = OrderedDict()
        self.hits = self.misses = 0

    def get(self, key, calculate):
        if key in self.values:
            self.hits += 1
            self.values.move_to_end(key)
            return self.values[key]
        result = calculate()
        self.misses += 1
        self.values[key] = result
        while len(self.values) > self.limit:
            self.values.popitem(last=False)
        return result
