"""ExperimentGraph: aggregate root of the experiment DAG.

Design: 04_class_diagram.puml (ExperimentGraph), SD-00 … SD-05, 03_crc_cards.md (ExperimentGraph).
Enforces INV-01 (acyclic, guard G5), INV-07 (child_ids = inverse of parent_ids), INV-08, INV-10, INV-14.
"""
from __future__ import annotations

from collections import deque
from collections.abc import Iterable, Mapping
from typing import Any

from .errors import CycleDetectedError, NodeNotFoundError, ValidationError
from .node import ExperimentNode
from .search import GraphSearchEngine, SearchQuery


class ExperimentGraph:
    """Holds every ExperimentNode and is the only object that changes edges (Structurer)."""

    def __init__(
        self,
        nodes: Iterable[ExperimentNode] = (),
        search_engine: GraphSearchEngine | None = None,
    ) -> None:
        """SD-00 / PR-04 / PR-09: index nodes, drop dangling parent ids, rebuild child_ids, reject cycles."""
        self._nodes: dict[str, ExperimentNode] = {}
        self._search_engine = search_engine or GraphSearchEngine()
        for node in nodes:
            if node.node_id in self._nodes:
                raise ValidationError(f"duplicate node id {node.node_id}")
            self._nodes[node.node_id] = node
        for node in self._nodes.values():
            for parent_id in node.parent_ids:
                if parent_id in self._nodes:
                    self._nodes[parent_id].link_child(node.node_id)
                else:
                    node.unlink_parent(parent_id)
        self._assert_acyclic()

    # ------------------------------------------------------------------ queries
    def get(self, node_id: str) -> ExperimentNode:
        """UC-01 2b, UC-02 A4a/B1a, UC-05 3b: return the node or raise NodeNotFoundError."""
        try:
            return self._nodes[node_id]
        except KeyError:
            raise NodeNotFoundError(f"experiment {node_id!r} does not exist") from None

    def has_node(self, node_id: str) -> bool:
        """UC-01 2b / UC-02 B1a: True if the id exists in this graph (INV-07)."""
        return node_id in self._nodes

    def nodes(self) -> list[ExperimentNode]:
        """UC-06 step 3 / SD-00: every node, oldest first (a new list, so INV-07 is protected)."""
        return sorted(self._nodes.values(), key=lambda n: (n.created_at, n.node_id))

    def edges(self) -> list[tuple[str, str]]:
        """UC-05 archive step 3 (Show archived) / PR-04: every stored (parent_id, child_id) pair."""
        return [(parent_id, node.node_id) for node in self.nodes() for parent_id in node.parent_ids]

    def visible_edges(self) -> list[tuple[str, str]]:
        """UC-05 archive step 2 / INV-14: the normal view, where archived nodes are skipped.

        Each visible node is linked to its nearest non-archived ancestors, through any chain of archived
        nodes (A → B(archived) → C(archived) → D gives A → D). A child of an archived root becomes a root.
        Stored parent_ids are not changed, so unarchiving restores the original lineage.
        """
        cache: dict[str, list[str]] = {}

        def visible_parents(node_id: str) -> list[str]:
            if node_id not in cache:
                found: list[str] = []
                for parent_id in self._nodes[node_id].parent_ids:
                    if self._nodes[parent_id].archived:
                        found.extend(visible_parents(parent_id))
                    else:
                        found.append(parent_id)
                cache[node_id] = list(dict.fromkeys(found))
            return cache[node_id]

        return [
            (parent_id, node.node_id)
            for node in self.nodes()
            if not node.archived
            for parent_id in visible_parents(node.node_id)
        ]

    def roots(self) -> list[ExperimentNode]:
        """UC-01 2a: nodes without parents."""
        return [node for node in self.nodes() if not node.parent_ids]

    def next_node_id(self) -> str:
        """INV-10: ``exp_0001``, ``exp_0002``, … (one more than the highest existing number)."""
        numbers = [int(i[4:]) for i in self._nodes if i.startswith("exp_") and i[4:].isdigit()]
        return f"exp_{max(numbers, default=0) + 1:04d}"

    def ancestors(self, node_id: str) -> set[str]:
        """UC-02 B / INV-01: ids reachable by following parent_ids (the node itself excluded)."""
        return self._reach(node_id, lambda n: n.parent_ids)

    def descendants(self, node_id: str) -> set[str]:
        """UC-02 B / INV-01: ids reachable by following child_ids (the node itself excluded)."""
        return self._reach(node_id, lambda n: n.child_ids)

    def search(self, query: SearchQuery) -> list[ExperimentNode]:
        """UC-06 step 3 / SD-06: delegate the matching to the GraphSearchEngine."""
        return self._search_engine.search(self.nodes(), query)

    # ------------------------------------------------------------------ commands
    def add_node(self, node: ExperimentNode) -> None:
        """UC-01 step 5 / UC-02 A5 / INV-07 / INV-10: add a node whose parents all exist, then record it as their child."""
        if node.node_id in self._nodes:
            raise ValidationError(f"duplicate node id {node.node_id}")
        parents = [self.get(parent_id) for parent_id in node.parent_ids]
        self._nodes[node.node_id] = node
        for parent in parents:
            parent.link_child(node.node_id)

    def create_node(
        self,
        title: str,
        parameters: Mapping[str, Any] | None = None,
        parent_ids: Iterable[str] = (),
    ) -> ExperimentNode:
        """UC-01 steps 2-5, 2b / SD-01: a new PLANNED node with zero, one or several parents."""
        unique_parents = list(dict.fromkeys(parent_ids))
        for parent_id in unique_parents:
            self.get(parent_id)
        node = ExperimentNode(self.next_node_id(), title, parameters=parameters, parent_ids=unique_parents)
        self.add_node(node)
        return node

    def branch(self, parent_id: str, title: str, inherit_keys: Iterable[str] | None = None) -> ExperimentNode:
        """UC-02 A / SD-02 (A4a): the parent creates the child (Creator); the graph adds and links it."""
        parent = self.get(parent_id)
        child = parent.branch_child(self.next_node_id(), title, inherit_keys)
        self.add_node(child)
        return child

    def link(self, parent_id: str, child_id: str) -> None:
        """UC-02 B, B1a, B2a, B2b, B3a / SD-04. G5/INV-01: refuse a parent that is the child or one of its descendants."""
        parent = self.get(parent_id)
        child = self.get(child_id)
        path = self._find_path(child_id, parent_id)
        if path is not None:
            raise CycleDetectedError(path + [child_id])
        if parent_id in child.parent_ids:
            return
        child.link_parent(parent_id)
        parent.link_child(child_id)

    def unlink(self, parent_id: str, child_id: str) -> None:
        """UC-02 C, C2a / SD-04: remove an existing edge in both directions (ValidationError if absent)."""
        parent = self.get(parent_id)
        child = self.get(child_id)
        if parent_id not in child.parent_ids:
            raise ValidationError(f"{parent_id} is not a parent of {child_id}")
        child.unlink_parent(parent_id)
        parent.unlink_child(child_id)

    def remove_node(self, node_id: str) -> list[str]:
        """UC-05 delete step 3, 3b, 3c / SD-05 / INV-08: children are never deleted; they move up to the parents.

        Each child loses the removed node as a parent and gains the removed node's parents instead
        (A → B → C, delete B ⇒ A → C), keeping lineage to the grandparents. A child of a removed root
        keeps its other parents or becomes a root. Returns the ids of the re-attached children.
        """
        node = self.get(node_id)
        children = node.child_ids
        grandparents = node.parent_ids
        for child_id in children:
            child = self._nodes[child_id]
            child.unlink_parent(node_id)
            for parent_id in grandparents:
                if parent_id not in child.parent_ids:
                    child.link_parent(parent_id)
                    self._nodes[parent_id].link_child(child_id)
        for parent_id in grandparents:
            self._nodes[parent_id].unlink_child(node_id)
        del self._nodes[node_id]
        return children

    # ------------------------------------------------------------------ guards / helpers
    def _find_path(self, start_id: str, goal_id: str) -> list[str] | None:
        """G5 / INV-01: shortest downward path start → … → goal following child_ids, or None."""
        previous: dict[str, str | None] = {start_id: None}
        queue = deque([start_id])
        while queue:
            current = queue.popleft()
            if current == goal_id:
                path = [current]
                while (step := previous[path[-1]]) is not None:
                    path.append(step)
                return path[::-1]
            for child_id in self._nodes[current].child_ids:
                if child_id not in previous:
                    previous[child_id] = current
                    queue.append(child_id)
        return None

    def _assert_acyclic(self) -> None:
        """INV-01 / PR-09: depth-first search; raise CycleDetectedError with the cycle path."""
        state: dict[str, int] = {}  # 1 = on the current path, 2 = finished
        for root in sorted(self._nodes):
            if root in state:
                continue
            path = [root]
            stack = [iter(self._nodes[root].child_ids)]
            state[root] = 1
            while stack:
                child_id = next(stack[-1], None)
                if child_id is None:
                    state[path.pop()] = 2
                    stack.pop()
                elif state.get(child_id) == 1:
                    raise CycleDetectedError(path[path.index(child_id):] + [child_id])
                elif child_id not in state:
                    state[child_id] = 1
                    path.append(child_id)
                    stack.append(iter(self._nodes[child_id].child_ids))

    def _reach(self, node_id: str, neighbours: Any) -> set[str]:
        self.get(node_id)
        seen: set[str] = set()
        queue = deque([node_id])
        while queue:
            for next_id in neighbours(self._nodes[queue.popleft()]):
                if next_id not in seen:
                    seen.add(next_id)
                    queue.append(next_id)
        return seen
