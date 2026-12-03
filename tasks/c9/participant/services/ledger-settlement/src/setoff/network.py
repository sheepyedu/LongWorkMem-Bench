"""Integer-capacity minimum-cost maximum flow for approved bilateral settlement routes."""
from dataclasses import dataclass
from heapq import heappop, heappush


@dataclass
class Edge:
    target: int
    opposite: int
    residual: int
    charge: int
    original: int


class Network:
    def __init__(self):
        self.nodes = {}
        self.arcs = []
        self.sealed = False

    def node(self, label):
        if label in self.nodes:
            return self.nodes[label]
        if self.sealed:
            raise ValueError("settlement network already valued")
        result = len(self.arcs)
        self.nodes[label] = result
        self.arcs.append([])
        return result

    def connect(self, origin, destination, capacity, cost):
        if self.sealed:
            raise ValueError("cannot amend a valued settlement network")
        if type(capacity) is not int or capacity < 0 or type(cost) is not int or cost < 0:
            raise ValueError("settlement route has invalid capacity or cost")
        a, b = self.node(origin), self.node(destination)
        if a == b:
            raise ValueError("settlement route has identical endpoints")
        forward = Edge(b, len(self.arcs[b]), capacity, cost, capacity)
        backward = Edge(a, len(self.arcs[a]), 0, -cost, 0)
        self.arcs[a].append(forward)
        self.arcs[b].append(backward)
        return forward

    def _path(self, first, price):
        distance = [None] * len(self.arcs)
        previous = [None] * len(self.arcs)
        distance[first] = 0
        remaining = [(0, first)]
        while remaining:
            seen, node = heappop(remaining)
            if distance[node] != seen:
                continue
            for index, edge in enumerate(self.arcs[node]):
                if not edge.residual:
                    continue
                reduced = edge.charge + price[node] - price[edge.target]
                if reduced < 0:
                    raise ArithmeticError("negative reduced cost in an augmented clearing network")
                new = seen + reduced
                old = distance[edge.target]
                if old is not None and old <= new:
                    continue
                distance[edge.target] = new
                previous[edge.target] = node, index
                heappush(remaining, (new, edge.target))
        return distance, previous

    def settle(self, origin, destination):
        if self.sealed:
            raise ValueError("settlement network already valued")
        first, last = self.node(origin), self.node(destination)
        if first == last:
            raise ValueError("setoff book lacks distinct source and sink")
        self.sealed = True
        price = [0] * len(self.arcs)
        cleared, expense = 0, 0
        while True:
            distance, previous = self._path(first, price)
            if distance[last] is None:
                break
            for node, value in enumerate(distance):
                if value is not None:
                    price[node] += value
            path = []
            at = last
            while at != first:
                parent, index = previous[at]
                edge = self.arcs[parent][index]
                path.append(edge)
                at = parent
            quantity = min(edge.residual for edge in path)
            for edge in path:
                edge.residual -= quantity
                self.arcs[edge.target][edge.opposite].residual += quantity
                expense += edge.charge * quantity
            cleared += quantity
        return cleared, expense
