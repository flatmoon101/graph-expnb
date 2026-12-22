"""ExperimentNode: one experiment and its lifecycle state machine.

Design: 04_class_diagram.puml (ExperimentNode), 05_state_diagram.puml (guards G1–G4, G6),
03_crc_cards.md (ExperimentNode). Information Expert for its own status, parameters and results.
"""
from __future__ import annotations

import copy
import math
from collections.abc import Iterable, Mapping
from datetime import datetime
from typing import Any

from .errors import EditNotAllowedError, InvalidTransitionError, MissingResultsError, ValidationError
from .status import NodeStatus


class ExperimentNode:
    """An experiment in the DAG (Information Holder with guarded behaviour)."""

    def __init__(
        self,
        node_id: str,
        title: str,
        *,
        status: NodeStatus = NodeStatus.PLANNED,
        parameters: Mapping[str, Any] | None = None,
        results: Mapping[str, float] | None = None,
        result_template: str | None = None,
        result_table: str = "",
        result_notes: str = "",
        notes: str = "",
        attachments: Iterable[str] | None = None,
        archived: bool = False,
        parent_ids: Iterable[str] | None = None,
        created_at: datetime | None = None,
        executed_at: datetime | None = None,
    ) -> None:
        """UC-01 step 5 / PR-10: build a node and validate INV-02, INV-11, INV-12, INV-13.

        Construction is not a transition: the repository uses it to rehydrate any status, so the
        constructor re-checks the invariants a stored file must satisfy.
        """
        if not isinstance(node_id, str) or not node_id.strip():
            raise ValidationError("node_id must be a non-empty string")
        self._node_id = node_id.strip()
        self._title = self._clean_name(title, "title")
        try:
            self._status = NodeStatus(status)
        except ValueError as exc:
            raise ValidationError(f"unknown status {status!r}") from exc
        self._parameters: dict[str, Any] = {
            self._clean_name(key, "parameter name"): value for key, value in (parameters or {}).items()
        }
        self._results: dict[str, float] = {
            self._clean_name(key, "metric name"): self._to_metric(value) for key, value in (results or {}).items()
        }
        self._result_template = result_template or None
        self._result_table = self._as_text(result_table, "result_table")
        self._result_notes = self._as_text(result_notes, "result_notes")
        self._notes = self._as_text(notes, "notes")
        self._attachments: list[str] = list(dict.fromkeys(attachments or []))
        self._archived = bool(archived)
        self._parent_ids: list[str] = list(dict.fromkeys(parent_ids or []))
        if self._node_id in self._parent_ids:
            raise ValidationError(f"{self._node_id} cannot be its own parent")
        self._child_ids: list[str] = []
        self._created_at = created_at or datetime.now().astimezone().replace(microsecond=0)
        self._executed_at = executed_at
        if self._status is NodeStatus.COMPLETED and not self._results:
            raise ValidationError(f"{self._node_id} is COMPLETED but has no recorded metric (INV-02)")
        if self._status is NodeStatus.PLANNED and (self._results or self._result_table):
            raise ValidationError(f"{self._node_id} is PLANNED but has recorded results (INV-13)")

    # ------------------------------------------------------------------ read-only properties
    @property
    def node_id(self) -> str:
        """INV-10: unique within the project, never changes."""
        return self._node_id

    @property
    def title(self) -> str:
        """INV-12: non-empty after trimming."""
        return self._title

    @property
    def status(self) -> NodeStatus:
        """INV-04: changed only by start/complete/abandon/reopen/replan."""
        return self._status

    @property
    def created_at(self) -> datetime:
        """UC-01 step 5: set once on creation."""
        return self._created_at

    @property
    def executed_at(self) -> datetime | None:
        """UC-03 step 7: time of the last completion; kept by reopen() and abandon()."""
        return self._executed_at

    @property
    def parameters(self) -> dict[str, Any]:
        """INV-03 / INV-05: a deep copy, so callers cannot bypass the G2 guard."""
        return copy.deepcopy(self._parameters)

    @property
    def results(self) -> dict[str, float]:
        """INV-05: a copy, so callers cannot bypass the G3 guard."""
        return dict(self._results)

    @property
    def result_template(self) -> str | None:
        """UC-03 step 2: name of the chosen ResultTemplate, or None."""
        return self._result_template

    @property
    def result_table(self) -> str:
        """UC-03 step 4: pasted Markdown/text table (G3)."""
        return self._result_table

    @property
    def result_notes(self) -> str:
        """UC-03 step 4 / INV-06: result-level note."""
        return self._result_notes

    @property
    def notes(self) -> str:
        """UC-03 step 5 / INV-06 / PR-03: Markdown + LaTeX experiment note."""
        return self._notes

    @property
    def attachments(self) -> list[str]:
        """UC-03 step 6 / PR-06: stored file names (a copy)."""
        return list(self._attachments)

    @property
    def archived(self) -> bool:
        """UC-05 / INV-14: orthogonal flag, not a lifecycle state."""
        return self._archived

    @property
    def parent_ids(self) -> list[str]:
        """INV-07 / PR-04: the persisted side of the lineage (a copy)."""
        return list(self._parent_ids)

    @property
    def child_ids(self) -> list[str]:
        """INV-07 / PR-04: derived by ExperimentGraph, never persisted (a copy)."""
        return list(self._child_ids)

    # ------------------------------------------------------------------ lifecycle (state machine)
    def start(self) -> None:
        """UC-03 step 1 / SD-03: PLANNED -> IN_PROGRESS. G4 from any other status (UC-03 7f)."""
        self._require_source("start", NodeStatus.PLANNED)
        self._transition(NodeStatus.IN_PROGRESS)

    def complete(self) -> None:
        """UC-03 step 7 / SD-03: IN_PROGRESS -> COMPLETED and stamp executed_at.

        G4 first (only from IN_PROGRESS), then G1/INV-02: at least one metric (UC-03 7e).
        executed_at is set on every completion, so it is the time of the last completion.
        """
        self._require_source("complete", NodeStatus.IN_PROGRESS)
        if not self._results:
            raise MissingResultsError(
                f"{self._node_id}: record at least one metric before completing the experiment"
            )
        self._transition(NodeStatus.COMPLETED)
        self._executed_at = datetime.now().astimezone().replace(microsecond=0)

    def abandon(self) -> None:
        """UC-03 7a: PLANNED, IN_PROGRESS or COMPLETED -> ABANDONED. Recorded results are kept."""
        self._require_source("abandon", NodeStatus.PLANNED, NodeStatus.IN_PROGRESS, NodeStatus.COMPLETED)
        self._transition(NodeStatus.ABANDONED)

    def reopen(self) -> None:
        """UC-03 7b / 7c: COMPLETED or ABANDONED -> IN_PROGRESS. Results and executed_at are kept."""
        self._require_source("reopen", NodeStatus.COMPLETED, NodeStatus.ABANDONED)
        self._transition(NodeStatus.IN_PROGRESS)

    def replan(self) -> None:
        """UC-03 1d / 7c / 7d: IN_PROGRESS or ABANDONED -> PLANNED.

        G6 / INV-13 (UC-03 1e): only while no metric and no result table is recorded, so a PLANNED
        experiment never holds results and nothing is thrown away by one click. Clears the template.
        """
        self._require_source("replan", NodeStatus.IN_PROGRESS, NodeStatus.ABANDONED)
        if self._results or self._result_table:
            raise InvalidTransitionError(
                self._status, NodeStatus.PLANNED, "replan",
                "remove the recorded metrics and result table first",
            )
        self._transition(NodeStatus.PLANNED)
        self._result_template = None

    # ------------------------------------------------------------------ editing
    def rename(self, title: str) -> None:
        """INV-06/INV-12: the title is editable in every state but must not be empty."""
        self._title = self._clean_name(title, "title")

    def set_parameter(self, key: str, value: Any) -> None:
        """UC-01 step 3 / UC-03 1a. G2: only in PLANNED or IN_PROGRESS."""
        self._require_parameters_editable()
        self._parameters[self._clean_name(key, "parameter name")] = value

    def remove_parameter(self, key: str) -> None:
        """UC-03 1a. G2: only in PLANNED or IN_PROGRESS."""
        self._require_parameters_editable()
        if key not in self._parameters:
            raise ValidationError(f"unknown parameter {key!r}")
        del self._parameters[key]

    def record_metric(self, name: str, value: float | str) -> None:
        """UC-03 step 3. G3: only IN_PROGRESS. INV-11: finite number (numeric strings accepted)."""
        self._require_results_editable()
        self._results[self._clean_name(name, "metric name")] = self._to_metric(value)

    def remove_metric(self, name: str) -> None:
        """UC-03 3a. G3: only IN_PROGRESS."""
        self._require_results_editable()
        if name not in self._results:
            raise ValidationError(f"unknown metric {name!r}")
        del self._results[name]

    def set_result_template(self, name: str | None) -> None:
        """UC-03 step 2. G3: only IN_PROGRESS. Template existence is checked by NotebookService."""
        self._require_results_editable()
        self._result_template = name or None

    def set_result_table(self, text: str) -> None:
        """UC-03 step 4 (pasted table). G3: only IN_PROGRESS."""
        self._require_results_editable()
        self._result_table = self._as_text(text, "result_table")

    def set_result_notes(self, text: str) -> None:
        """UC-03 step 4. INV-06: editable in every state."""
        self._result_notes = self._as_text(text, "result_notes")

    def set_notes(self, text: str) -> None:
        """UC-03 step 5 (Markdown + LaTeX). INV-06: editable in every state."""
        self._notes = self._as_text(text, "notes")

    def add_attachment(self, filename: str) -> None:
        """UC-03 step 6. INV-06: editable in every state; names are unique per node."""
        name = self._clean_name(filename, "attachment name")
        if name in self._attachments:
            raise ValidationError(f"attachment {name!r} already exists")
        self._attachments.append(name)

    def remove_attachment(self, filename: str) -> None:
        """UC-03 step 6. INV-06: editable in every state."""
        if filename not in self._attachments:
            raise ValidationError(f"unknown attachment {filename!r}")
        self._attachments.remove(filename)

    def archive(self) -> None:
        """UC-05 archive step 2 / INV-06 / INV-14: hide the node in any status; the stored lineage is kept."""
        self._archived = True

    def unarchive(self) -> None:
        """UC-05 1a / INV-14: show the node and its own links again."""
        self._archived = False

    # ------------------------------------------------------------------ lineage
    def branch_child(self, child_id: str, title: str, inherit_keys: Iterable[str] | None = None) -> ExperimentNode:
        """UC-02 A4 (Creator). INV-09: a PLANNED child with the chosen parameters and one parent.

        ``inherit_keys=None`` inherits every parameter; an unknown key raises ValidationError (UC-02 A2c).
        Allowed in every status (UC-02 A5a): the way to try new parameters while a COMPLETED run stays locked (INV-03).
        """
        if inherit_keys is None:
            chosen = dict(self._parameters)
        else:
            keys = list(dict.fromkeys(inherit_keys))
            unknown = [key for key in keys if key not in self._parameters]
            if unknown:
                raise ValidationError(f"unknown parameter(s) to inherit: {', '.join(unknown)}")
            chosen = {key: self._parameters[key] for key in keys}
        return ExperimentNode(child_id, title, parameters=copy.deepcopy(chosen), parent_ids=[self._node_id])

    def link_parent(self, parent_id: str) -> None:
        """UC-02 B: record a parent reference. Called only by ExperimentGraph after its cycle check."""
        if parent_id not in self._parent_ids:
            self._parent_ids.append(parent_id)

    def unlink_parent(self, parent_id: str) -> None:
        """UC-02 C / UC-05 delete step 3: drop a parent reference. Called only by ExperimentGraph."""
        if parent_id not in self._parent_ids:
            raise ValidationError(f"{parent_id} is not a parent of {self._node_id}")
        self._parent_ids.remove(parent_id)

    def link_child(self, child_id: str) -> None:
        """PR-04: record a derived child reference. Called only by ExperimentGraph."""
        if child_id not in self._child_ids:
            self._child_ids.append(child_id)

    def unlink_child(self, child_id: str) -> None:
        """UC-02 C / UC-05 delete step 3: drop a derived child reference. Called only by ExperimentGraph."""
        if child_id not in self._child_ids:
            raise ValidationError(f"{child_id} is not a child of {self._node_id}")
        self._child_ids.remove(child_id)

    # ------------------------------------------------------------------ guards
    def _transition(self, target: NodeStatus) -> None:
        """G4 / INV-04: move to ``target`` only if the transition table allows it."""
        if not self._status.can_transition_to(target):
            raise InvalidTransitionError(self._status, target)
        self._status = target

    def _require_source(self, event: str, *allowed: NodeStatus) -> None:
        """G4 / INV-04: the event is only allowed from these statuses (05_state_diagram.puml legend).

        Needed next to the table because IN_PROGRESS is reached by start() and by reopen().
        """
        if self._status not in allowed:
            raise InvalidTransitionError(self._status, None, event)

    def _require_parameters_editable(self) -> None:
        """G2 / INV-03 / INV-05 (UC-03 1b, 1c): parameters are editable only in PLANNED and IN_PROGRESS."""
        if self._status not in (NodeStatus.PLANNED, NodeStatus.IN_PROGRESS):
            hint = (
                "reopen it, or branch from it to try new parameters"
                if self._status is NodeStatus.COMPLETED
                else "reopen it first"
            )
            raise EditNotAllowedError(
                f"edit not allowed: parameters of a {self._status.value} experiment are locked; {hint}"
            )

    def _require_results_editable(self) -> None:
        """G3 / INV-05 (UC-03 3c, 3d): metrics, result table and template are editable only while IN_PROGRESS."""
        if self._status is not NodeStatus.IN_PROGRESS:
            hint = "press Start first" if self._status is NodeStatus.PLANNED else "reopen it first"
            raise EditNotAllowedError(
                f"edit not allowed: results can only be edited while in progress "
                f"(experiment is {self._status.value}); {hint}"
            )

    # ------------------------------------------------------------------ value checks (private)
    @staticmethod
    def _clean_name(value: Any, what: str) -> str:
        """INV-12: names and titles are non-empty strings after trimming."""
        if not isinstance(value, str) or not value.strip():
            raise ValidationError(f"{what} must not be empty")
        return value.strip()

    @staticmethod
    def _to_metric(value: Any) -> float:
        """INV-11: metrics are finite floats; numeric strings such as "0.93" are accepted."""
        if isinstance(value, bool):
            raise ValidationError("metric value must be a number, not a boolean")
        try:
            number = float(value.strip() if isinstance(value, str) else value)
        except (TypeError, ValueError) as exc:
            raise ValidationError(f"metric value must be a number, got {value!r}") from exc
        if not math.isfinite(number):
            raise ValidationError(f"metric value must be finite, got {value!r}")
        return number

    @staticmethod
    def _as_text(value: Any, what: str) -> str:
        """PR-02/PR-03: notes, result notes and tables are text (None counts as empty)."""
        if value is None:
            return ""
        if not isinstance(value, str):
            raise ValidationError(f"{what} must be text")
        return value

    def __repr__(self) -> str:
        return f"ExperimentNode({self._node_id!r}, {self._title!r}, {self._status.value})"
