"""Domain exception hierarchy (the "errors" package of 04_class_diagram.puml).

NotebookError
├── NodeNotFoundError
├── ProjectNotFoundError
├── ValidationError
├── CycleDetectedError          (G5)
└── StateGuardError
    ├── InvalidTransitionError  (G4, G6)
    ├── MissingResultsError     (G1)
    └── EditNotAllowedError     (G2, G3)
"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .status import NodeStatus


class NotebookError(Exception):
    """Base class of every domain error; the UI catches this one type (AGENTS.md §4)."""


class NodeNotFoundError(NotebookError):
    """An experiment id does not exist in the project (UC-01 2b, UC-02 A4a/B1a, UC-05 3b)."""


class ProjectNotFoundError(NotebookError):
    """A project id does not exist in the notebook (UC-04 2b)."""


class ValidationError(NotebookError):
    """Input or stored data breaks a domain rule (INV-11, INV-12, INV-15, PR-10, UC-06 2a, ...)."""


class CycleDetectedError(NotebookError):
    """G5 / INV-01: a parent link would make the experiment graph cyclic (UC-02 B2a/B2b)."""

    def __init__(self, path: list[str]) -> None:
        self.path: list[str] = list(path)
        super().__init__("cycle detected: " + " → ".join(self.path))


class StateGuardError(NotebookError):
    """Base class of every lifecycle guard error (05_state_diagram.puml)."""


class InvalidTransitionError(StateGuardError):
    """G4 / INV-04 (UC-03 7f): a move that is not in the state diagram; G6 (UC-03 1e) with a reason."""

    def __init__(self, current: NodeStatus, target: NodeStatus | None, event: str = "", reason: str = "") -> None:
        self.current: NodeStatus = current
        self.target: NodeStatus | None = target
        self.event: str = event
        self.reason: str = reason
        action = f"{event}() " if event else ""
        if reason:
            why = reason
        elif target is not None:
            why = f"-> {target.value} is not allowed"
        else:
            why = "not allowed in this status"
        super().__init__(f"invalid transition: cannot {action}an experiment that is {current.value} ({why})")


class MissingResultsError(StateGuardError):
    """G1 / INV-02 (UC-03 7e): complete() needs at least one recorded metric."""


class EditNotAllowedError(StateGuardError):
    """G2 / G3 / INV-03 / INV-05 (UC-03 1b, 1c, 3c, 3d): the field cannot be edited in this status."""
