"""Incremental maximum of measured card heights, without rescanning cards."""

from collections import Counter
import heapq


class CardHeightIndex:
    def __init__(self):
        self.heights = {}
        self.counts = Counter()
        self.heap = []

    def replace(self, heights):
        self.heights = dict(heights)
        self.counts = Counter(self.heights.values())
        self.heap = [-height for height in self.counts]
        heapq.heapify(self.heap)

    def update(self, heights):
        for identifier, height in heights.items():
            previous = self.heights.get(identifier)
            if previous == height:
                continue
            if previous is not None:
                self.counts[previous] -= 1
                if self.counts[previous] == 0:
                    del self.counts[previous]
            if height not in self.counts:
                heapq.heappush(self.heap, -height)
            self.counts[height] += 1
            self.heights[identifier] = height
        if len(self.heap) > 2 * len(self.counts) + 64:
            self.heap = [-height for height in self.counts]
            heapq.heapify(self.heap)

    def maximum(self, default=0):
        while self.heap and -self.heap[0] not in self.counts:
            heapq.heappop(self.heap)
        return -self.heap[0] if self.heap else default
