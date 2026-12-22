"""Project: a named research line (e.g. "Leaf disease classification") owning one experiment DAG.

Design: 04_class_diagram.puml (Project), 03_crc_cards.md (Project), UC-04, SD-07. One notebook holds several
projects; each has its own experiments, ids (exp_0001 …), graph, search scope and attachments (INV-16).
Result templates are shared by all projects (01_problem_brief.md group decision 6).
"""
from __future__ import annotations

from datetime import datetime

from .errors import ValidationError
from .graph import ExperimentGraph


class Project:
    """Aggregate root above ExperimentGraph (Information Holder)."""

    def __init__(
        self,
        project_id: str,
        name: str,
        *,
        description: str = "",
        archived: bool = False,
        created_at: datetime | None = None,
        graph: ExperimentGraph | None = None,
    ) -> None:
        """UC-04 step 2 / INV-12 / INV-15: a stable folder-safe id (lowercase ASCII letters, digits, - and _) and a name."""
        if (
            not isinstance(project_id, str)
            or not project_id
            or not all(ch.isascii() and (ch.isalnum() or ch in "-_") for ch in project_id)
            or project_id != project_id.lower()
        ):
            raise ValidationError(f"invalid project id {project_id!r}")
        self._project_id = project_id
        self._name = self._clean_name(name)
        self._description = self._as_text(description)
        self._archived = bool(archived)
        self._created_at = created_at or datetime.now().astimezone()
        self._graph = graph if graph is not None else ExperimentGraph()

    # ------------------------------------------------------------------ read-only properties
    @property
    def project_id(self) -> str:
        """UC-04 / INV-15: folder-safe slug, never changes."""
        return self._project_id

    @property
    def name(self) -> str:
        """UC-04 / INV-15: display name, non-empty (uniqueness is checked by NotebookService)."""
        return self._name

    @property
    def description(self) -> str:
        """UC-04 step 1: Markdown description shown above the graph."""
        return self._description

    @property
    def archived(self) -> bool:
        """UC-04 1c: archived projects are hidden from the project switcher."""
        return self._archived

    @property
    def created_at(self) -> datetime:
        """UC-04 / PR-11: creation time; the switcher lists projects oldest first."""
        return self._created_at

    @property
    def graph(self) -> ExperimentGraph:
        """INV-16: the project's own experiment DAG (aggregate root of its experiments)."""
        return self._graph

    # ------------------------------------------------------------------ commands
    def rename(self, name: str) -> None:
        """UC-04 1a / INV-12 / INV-15: change the display name only; the id never changes."""
        self._name = self._clean_name(name)

    def set_description(self, text: str) -> None:
        """UC-04 1a: replace the Markdown description."""
        self._description = self._as_text(text)

    def archive(self) -> None:
        """UC-04 1c: hide the project from the switcher; nothing is deleted."""
        self._archived = True

    def unarchive(self) -> None:
        """UC-04 1d: show the project in the switcher again."""
        self._archived = False

    # ------------------------------------------------------------------ private
    @staticmethod
    def _clean_name(value: object) -> str:
        """INV-12: a project name is a non-empty string after trimming."""
        if not isinstance(value, str) or not value.strip():
            raise ValidationError("project name must not be empty")
        return value.strip()

    @staticmethod
    def _as_text(value: object) -> str:
        """UC-04 step 1: the description is text (None counts as empty)."""
        if value is None:
            return ""
        if not isinstance(value, str):
            raise ValidationError("project description must be text")
        return value

    def __repr__(self) -> str:
        return f"Project({self._project_id!r}, {self._name!r})"
