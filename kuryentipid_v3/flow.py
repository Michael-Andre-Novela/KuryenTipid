"""Exact integral minimum-cost flow for the V3 aggregate decoder.

Original arcs have nonnegative integer capacities and costs. Residual reverse
arcs may have negative costs. Shortest augmenting paths use Bellman--Ford and
all arithmetic remains integer. The function sends the requested amount when
possible, otherwise a maximum flow of minimum cost.

The source-side/cut fields certify maximum flow only when the sink is outside
the returned source side. In particular, callers must not interpret the cut
fields as an infeasibility certificate merely because a requested amount was
reached before all possible source-to-sink flow was exhausted.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Iterable


class FlowError(ValueError):
    """Invalid flow input or an internal invariant failure, not infeasibility."""


@dataclass(frozen=True)
class Arc:
    arc_id: str
    tail: str
    head: str
    capacity: int
    cost: int


@dataclass(frozen=True)
class FlowResult:
    flow_value: int
    total_cost: int
    arc_flows: tuple[tuple[str, int], ...]
    source_side: tuple[str, ...]
    cut_arc_ids: tuple[str, ...]
    cut_capacity: int
    augmentations: int


@dataclass
class _Edge:
    tail: int
    head: int
    capacity: int
    cost: int
    reverse: int


def _nonnegative_integer(value: object, label: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise FlowError(f"{label} must be a nonnegative integer")


def _name(value: object, label: str) -> None:
    if not isinstance(value, str) or not value:
        raise FlowError(f"{label} must be a nonempty string")


def _shortest_paths(
    edges: list[_Edge], node_count: int, source: int
) -> tuple[list[int | None], list[int | None]]:
    distances: list[int | None] = [None] * node_count
    parents: list[int | None] = [None] * node_count
    distances[source] = 0

    for _ in range(node_count - 1):
        changed = False
        for edge_index, edge in enumerate(edges):
            start = distances[edge.tail]
            if edge.capacity <= 0 or start is None:
                continue
            candidate = start + edge.cost
            old = distances[edge.head]
            # Strict improvement leaves equal-cost predecessor choices stable.
            if old is None or candidate < old:
                distances[edge.head] = candidate
                parents[edge.head] = edge_index
                changed = True
        if not changed:
            break

    for edge in edges:
        start = distances[edge.tail]
        end = distances[edge.head]
        if edge.capacity > 0 and start is not None:
            if end is None or start + edge.cost < end:
                raise FlowError("reachable negative residual cycle or path invariant failure")
    return distances, parents


def _verify_no_negative_cycle(edges: list[_Edge], node_count: int) -> None:
    """A super-source check covers residual components unreachable from source."""
    distances = [0] * node_count
    for iteration in range(node_count):
        changed = False
        for edge in edges:
            if edge.capacity > 0 and distances[edge.tail] + edge.cost < distances[edge.head]:
                distances[edge.head] = distances[edge.tail] + edge.cost
                changed = True
        if not changed:
            return
        if iteration == node_count - 1:
            raise FlowError("negative residual cycle: minimum-cost certificate failed")


def solve_min_cost_flow(
    arcs: Iterable[Arc], source: str, sink: str, required_flow: int
) -> FlowResult:
    """Return exact minimum cost for up to ``required_flow`` integral units.

    A result with ``flow_value < required_flow`` is a maximum-flow certificate:
    the sink is not residual-reachable, and the original crossing cut capacity
    equals the delivered flow. Zero-capacity crossing arcs are included so a
    decoder can explain unavailable or unapproved routes.

    Sorting by arc ID makes ties independent of the input iterable's order.
    Parallel arcs, antiparallel arcs and nonnegative-cost self-loops are valid.
    The input objects are never mutated.
    """
    _name(source, "source")
    _name(sink, "sink")
    if source == sink:
        raise FlowError("source and sink must differ")
    _nonnegative_integer(required_flow, "required_flow")
    try:
        originals = list(arcs)
    except TypeError as exc:
        raise FlowError("arcs must be an iterable of Arc objects") from exc

    ids: set[str] = set()
    names = {source, sink}
    for arc in originals:
        if not isinstance(arc, Arc):
            raise FlowError("each arc must be an Arc object")
        _name(arc.arc_id, "arc_id")
        _name(arc.tail, f"{arc.arc_id}.tail")
        _name(arc.head, f"{arc.arc_id}.head")
        if arc.arc_id in ids:
            raise FlowError(f"duplicate arc_id: {arc.arc_id}")
        ids.add(arc.arc_id)
        _nonnegative_integer(arc.capacity, f"{arc.arc_id}.capacity")
        _nonnegative_integer(arc.cost, f"{arc.arc_id}.cost")
        names.update((arc.tail, arc.head))
    originals.sort(key=lambda arc: arc.arc_id)
    ordered_names = sorted(names)
    indices = {name: index for index, name in enumerate(ordered_names)}
    start, target = indices[source], indices[sink]
    edges: list[_Edge] = []
    adjacency: list[list[int]] = [[] for _ in ordered_names]
    for arc in originals:
        tail, head = indices[arc.tail], indices[arc.head]
        forward = len(edges)
        edges.append(_Edge(tail, head, arc.capacity, arc.cost, forward + 1))
        edges.append(_Edge(head, tail, 0, -arc.cost, forward))
        adjacency[tail].append(forward)
        adjacency[head].append(forward + 1)

    delivered = total_cost = augmentations = 0
    while delivered < required_flow:
        distances, parents = _shortest_paths(edges, len(ordered_names), start)
        if distances[target] is None:
            break
        path: list[int] = []
        seen: set[int] = set()
        node = target
        while node != start:
            if node in seen or parents[node] is None:
                raise FlowError("shortest-path predecessor chain is invalid")
            seen.add(node)
            edge_index = parents[node]
            edge = edges[edge_index]
            if edge.head != node or edge.capacity <= 0:
                raise FlowError("shortest-path edge is not residual-feasible")
            path.append(edge_index)
            node = edge.tail
        if not path:
            raise FlowError("empty augmenting path with distinct terminals")
        step = min(required_flow - delivered, *(edges[index].capacity for index in path))
        path_cost = sum(edges[index].cost for index in path)
        if step <= 0 or path_cost != distances[target]:
            raise FlowError("augmenting-path amount or cost invariant failed")
        for index in path:
            edge = edges[index]
            edge.capacity -= step
            edges[edge.reverse].capacity += step
        delivered += step
        total_cost += step * path_cost
        augmentations += 1

    # Reconstruct and validate independently of the augmentation bookkeeping.
    balances = [0] * len(ordered_names)
    actual_cost = 0
    flows: list[tuple[str, int]] = []
    for index, arc in enumerate(originals):
        forward, reverse = edges[2 * index], edges[2 * index + 1]
        flow = arc.capacity - forward.capacity
        if not 0 <= flow <= arc.capacity or reverse.capacity != flow:
            raise FlowError("arc capacity or residual reverse-pair invariant failed")
        balances[forward.tail] -= flow
        balances[forward.head] += flow
        actual_cost += arc.cost * flow
        flows.append((arc.arc_id, flow))
    expected = [0] * len(ordered_names)
    expected[start], expected[target] = -delivered, delivered
    if balances != expected or actual_cost != total_cost:
        raise FlowError("flow conservation or total cost invariant failed")
    _verify_no_negative_cycle(edges, len(ordered_names))

    reachable = {start}
    pending = deque([start])
    while pending:
        node = pending.popleft()
        for edge_index in adjacency[node]:
            edge = edges[edge_index]
            if edge.capacity > 0 and edge.head not in reachable:
                reachable.add(edge.head)
                pending.append(edge.head)
    cut = tuple(
        arc.arc_id
        for arc in originals
        if indices[arc.tail] in reachable and indices[arc.head] not in reachable
    )
    cut_set = set(cut)
    cut_capacity = sum(arc.capacity for arc in originals if arc.arc_id in cut_set)
    if delivered < required_flow and (target in reachable or cut_capacity != delivered):
        raise FlowError("maximum-flow cut certificate failed")

    return FlowResult(
        flow_value=delivered,
        total_cost=total_cost,
        arc_flows=tuple(flows),
        source_side=tuple(name for name in ordered_names if indices[name] in reachable),
        cut_arc_ids=cut,
        cut_capacity=cut_capacity,
        augmentations=augmentations,
    )
