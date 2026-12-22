"""NodeStatus: the four lifecycle statuses and the table of allowed moves.

Design: 04_class_diagram.puml (NodeStatus), 05_state_diagram.puml (transition table), 01_problem_brief.md §6.
"""
from __future__ import annotations

from enum import StrEnum


class NodeStatus(StrEnum):
    """Lifecycle status of an ExperimentNode (INV-04). There is no final status."""

    PLANNED = "PLANNED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    ABANDONED = "ABANDONED"

    def can_transition_to(self, target: NodeStatus) -> bool:
        """G4 / INV-04: True only for the moves drawn in 05_state_diagram.puml.

        PLANNED -> {IN_PROGRESS, ABANDONED}; IN_PROGRESS -> {COMPLETED, ABANDONED, PLANNED};
        COMPLETED -> {IN_PROGRESS, ABANDONED}; ABANDONED -> {IN_PROGRESS, PLANNED}.
        """
        return target in _TRANSITIONS[self]


_TRANSITIONS: dict[NodeStatus, frozenset[NodeStatus]] = {
    NodeStatus.PLANNED: frozenset({NodeStatus.IN_PROGRESS, NodeStatus.ABANDONED}),
    NodeStatus.IN_PROGRESS: frozenset({NodeStatus.COMPLETED, NodeStatus.ABANDONED, NodeStatus.PLANNED}),
    NodeStatus.COMPLETED: frozenset({NodeStatus.IN_PROGRESS, NodeStatus.ABANDONED}),
    NodeStatus.ABANDONED: frozenset({NodeStatus.IN_PROGRESS, NodeStatus.PLANNED}),
}
