"""NotebookService: the use-case controller / facade used by the UI.

Design: 04_class_diagram.puml (NotebookService), SD-00 … SD-07, 03_crc_cards.md (NotebookService).
Every command finds the project and node, delegates the rule to the domain objects, then persists every
changed file immediately (PR-05). Domain exceptions propagate unchanged (TC-62).

Several projects (UC-04): every experiment method takes the ``project_id`` it works in. Which
project is open is UI state, not service state, so two browser tabs can show different projects.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from .errors import ProjectNotFoundError, ValidationError
from .graph import ExperimentGraph
from .node import ExperimentNode
from .project import Project
from .repository import NodeStorageRepository
from .search import SearchQuery
from .templates import ResultTemplate
from .values import parse_scalar


class NotebookService:
    """Single entry point of the UI (GRASP Controller + Facade)."""

    def __init__(self, repository: NodeStorageRepository) -> None:
        """SD-00: load every project (and its graph) and the shared result templates."""
        self._repository = repository
        self._projects: dict[str, Project] = {
            project_id: repository.load_project(project_id) for project_id in repository.list_project_ids()
        }
        self._templates: list[ResultTemplate] = repository.load_templates()

    @staticmethod
    def open(root: str | Path) -> NotebookService:
        """SD-00: build the repository here so the UI never touches it (AGENTS.md §4)."""
        return NotebookService(NodeStorageRepository(root))

    # ================================================================== UC-04 Manage Projects
    def list_projects(self, include_archived: bool = False) -> list[Project]:
        """UC-04 step 3, 1b, 1c: projects oldest first; archived ones only on request."""
        projects = sorted(self._projects.values(), key=lambda p: (p.created_at, p.project_id))
        return [p for p in projects if include_archived or not p.archived]

    def get_project(self, project_id: str) -> Project:
        """UC-04 step 3: the project, or ProjectNotFoundError (UC-04 2b)."""
        try:
            return self._projects[project_id]
        except KeyError:
            raise ProjectNotFoundError(f"project {project_id!r} does not exist") from None

    def create_project(self, name: str, description: str = "") -> Project:
        """UC-04 steps 1-2, 2a / SD-07 / INV-15: new empty project; names unique ignoring case; id = slug of the name."""
        project = Project(self._new_project_id(name), name, description=description)
        self._require_unique_name(project.name)
        self._projects[project.project_id] = project
        self._repository.save_project(project)
        return project

    def rename_project(self, project_id: str, name: str) -> None:
        """UC-04 1a, 2a / INV-15: display name only; the folder (project_id) and experiment ids stay the same."""
        project = self.get_project(project_id)
        self._require_unique_name(name.strip() if isinstance(name, str) else name, exclude=project_id)
        project.rename(name)
        self._repository.save_project(project)

    def set_project_description(self, project_id: str, text: str) -> None:
        """UC-04 1a: replace the project's Markdown description."""
        project = self.get_project(project_id)
        project.set_description(text)
        self._repository.save_project(project)

    def archive_project(self, project_id: str) -> None:
        """UC-04 1c / SD-07: hide the project from the switcher; nothing is deleted."""
        project = self.get_project(project_id)
        project.archive()
        self._repository.save_project(project)

    def unarchive_project(self, project_id: str) -> None:
        """UC-04 1d: show an archived project in the switcher again."""
        project = self.get_project(project_id)
        project.unarchive()
        self._repository.save_project(project)

    def delete_project(self, project_id: str) -> None:
        """UC-04 1e / SD-07 / PR-08: remove the project with all its experiments and attachments (the UI confirms first)."""
        self.get_project(project_id)
        del self._projects[project_id]
        self._repository.delete_project(project_id)

    # ================================================================== experiment queries
    def list_experiments(self, project_id: str, include_archived: bool = False) -> list[ExperimentNode]:
        """UC-05 archive step 2 / INV-14: nodes of the project, oldest first; archived ones only on request."""
        return [n for n in self._graph(project_id).nodes() if include_archived or not n.archived]

    def get_experiment(self, project_id: str, node_id: str) -> ExperimentNode:
        """UC-03 precondition: the node of a project (NodeNotFoundError if absent)."""
        return self._graph(project_id).get(node_id)

    def edges(self, project_id: str, include_archived: bool = False) -> list[tuple[str, str]]:
        """UC-05 archive steps 2-3 / INV-14: normal view with archived nodes skipped, children under the nearest visible ancestor.

        ``include_archived=True`` returns the stored lineage (Show archived).
        """
        graph = self._graph(project_id)
        return graph.edges() if include_archived else graph.visible_edges()

    def templates(self) -> list[ResultTemplate]:
        """UC-03 step 2 / PR-07: result templates shared by every project."""
        return list(self._templates)

    # ================================================================== UC-01 Plan Experiment
    def create_experiment(
        self,
        project_id: str,
        title: str,
        parameters: Mapping[str, Any] | None = None,
        parent_ids: Iterable[str] = (),
    ) -> ExperimentNode:
        """UC-01 / SD-01 / PR-05: create a PLANNED node (root or several parents) and save it."""
        typed = {key: self._coerce(value) for key, value in (parameters or {}).items()}
        node = self._graph(project_id).create_node(title, typed, parent_ids)
        self._repository.save_node(project_id, node)
        return node

    # ================================================================== UC-02 A Branch
    def branch_experiment(
        self, project_id: str, parent_id: str, title: str, inherit_keys: Iterable[str] | None = None
    ) -> ExperimentNode:
        """UC-02 A / SD-02: branch a PLANNED child; only the child's file changes (PR-04)."""
        child = self._graph(project_id).branch(parent_id, title, inherit_keys)
        self._repository.save_node(project_id, child)
        return child

    # ================================================================== UC-03 Run & Record Results
    def rename_experiment(self, project_id: str, node_id: str, title: str) -> None:
        """UC-03 5a / INV-06, INV-12: rename in any status."""
        node = self.get_experiment(project_id, node_id)
        node.rename(title)
        self._repository.save_node(project_id, node)

    def set_parameter(self, project_id: str, node_id: str, key: str, value: Any) -> None:
        """UC-03 1a, 1b, 1c: text values are typed via parse_scalar; G2 is enforced by the node."""
        node = self.get_experiment(project_id, node_id)
        node.set_parameter(key, self._coerce(value))
        self._repository.save_node(project_id, node)

    def remove_parameter(self, project_id: str, node_id: str, key: str) -> None:
        """UC-03 1a. G2 (1b, 1c) is enforced by the node."""
        node = self.get_experiment(project_id, node_id)
        node.remove_parameter(key)
        self._repository.save_node(project_id, node)

    def start_experiment(self, project_id: str, node_id: str) -> None:
        """UC-03 step 1 / SD-03: PLANNED → IN_PROGRESS."""
        node = self.get_experiment(project_id, node_id)
        node.start()
        self._repository.save_node(project_id, node)

    def replan_experiment(self, project_id: str, node_id: str) -> None:
        """UC-03 1d, 1e, 7c, 7d / SD-03: back to PLANNED (G6: only while no results are recorded)."""
        node = self.get_experiment(project_id, node_id)
        node.replan()
        self._repository.save_node(project_id, node)

    def record_metric(self, project_id: str, node_id: str, name: str, value: float | str) -> None:
        """UC-03 step 3 / SD-03: G3 and INV-11 are enforced by ExperimentNode.record_metric."""
        node = self.get_experiment(project_id, node_id)
        node.record_metric(name, value)
        self._repository.save_node(project_id, node)

    def remove_metric(self, project_id: str, node_id: str, name: str) -> None:
        """UC-03 3a. G3 is enforced by the node."""
        node = self.get_experiment(project_id, node_id)
        node.remove_metric(name)
        self._repository.save_node(project_id, node)

    def set_result_template(self, project_id: str, node_id: str, template_name: str | None) -> None:
        """UC-03 step 2, 2a / SD-03: the template must be one of templates(); G3 by the node."""
        if template_name and template_name not in {t.name for t in self._templates}:
            raise ValidationError(f"unknown result template {template_name!r}")
        node = self.get_experiment(project_id, node_id)
        node.set_result_template(template_name)
        self._repository.save_node(project_id, node)

    def set_result_table(self, project_id: str, node_id: str, text: str) -> None:
        """UC-03 step 4. G3 is enforced by the node."""
        node = self.get_experiment(project_id, node_id)
        node.set_result_table(text)
        self._repository.save_node(project_id, node)

    def set_result_notes(self, project_id: str, node_id: str, text: str) -> None:
        """UC-03 step 4. INV-06."""
        node = self.get_experiment(project_id, node_id)
        node.set_result_notes(text)
        self._repository.save_node(project_id, node)

    def set_notes(self, project_id: str, node_id: str, text: str) -> None:
        """UC-03 step 5 (Markdown + LaTeX). INV-06."""
        node = self.get_experiment(project_id, node_id)
        node.set_notes(text)
        self._repository.save_node(project_id, node)

    def complete_experiment(self, project_id: str, node_id: str) -> None:
        """UC-03 step 7, 7e / SD-03: G1 (MissingResultsError) and G4 are enforced by the node."""
        node = self.get_experiment(project_id, node_id)
        node.complete()
        self._repository.save_node(project_id, node)

    def abandon_experiment(self, project_id: str, node_id: str) -> None:
        """UC-03 7a / SD-03: abandon from PLANNED, IN_PROGRESS or COMPLETED; results kept."""
        node = self.get_experiment(project_id, node_id)
        node.abandon()
        self._repository.save_node(project_id, node)

    def reopen_experiment(self, project_id: str, node_id: str) -> None:
        """UC-03 7b, 7c / SD-03: reopen a COMPLETED or ABANDONED node; results kept."""
        node = self.get_experiment(project_id, node_id)
        node.reopen()
        self._repository.save_node(project_id, node)

    def add_attachment(self, project_id: str, node_id: str, filename: str, data: bytes) -> str:
        """UC-03 step 6, 6a / PR-06: store the file, list it on the node, save; returns the stored name."""
        node = self.get_experiment(project_id, node_id)
        stored = self._repository.save_attachment(project_id, node_id, filename, data)
        node.add_attachment(stored)
        self._repository.save_node(project_id, node)
        return stored

    def remove_attachment(self, project_id: str, node_id: str, filename: str) -> None:
        """UC-03 step 6 / PR-06."""
        node = self.get_experiment(project_id, node_id)
        node.remove_attachment(filename)
        self._repository.delete_attachment(project_id, node_id, filename)
        self._repository.save_node(project_id, node)

    def attachment_path(self, project_id: str, node_id: str, filename: str) -> Path:
        """UC-03 step 6 / PR-06: where the UI can display an attachment from (it never reads or writes it)."""
        self.get_experiment(project_id, node_id)
        return self._repository.attachment_path(project_id, node_id, filename)

    # ================================================================== UC-02 B/C Link / Unlink Lineage
    def link_parent(self, project_id: str, child_id: str, parent_id: str) -> None:
        """UC-02 B / SD-04: G5 (CycleDetectedError) is enforced by the graph; only the child file changes."""
        graph = self._graph(project_id)
        graph.link(parent_id, child_id)
        self._repository.save_node(project_id, graph.get(child_id))

    def unlink_parent(self, project_id: str, child_id: str, parent_id: str) -> None:
        """UC-02 C / SD-04: only the child file changes."""
        graph = self._graph(project_id)
        graph.unlink(parent_id, child_id)
        self._repository.save_node(project_id, graph.get(child_id))

    # ================================================================== UC-05 Archive or Delete
    def archive_experiment(self, project_id: str, node_id: str) -> None:
        """UC-05 archive / SD-05 / INV-14: hidden from list and search; only the archived flag is saved."""
        node = self.get_experiment(project_id, node_id)
        node.archive()
        self._repository.save_node(project_id, node)

    def unarchive_experiment(self, project_id: str, node_id: str) -> None:
        """UC-05 1a: the node and its own links appear again."""
        node = self.get_experiment(project_id, node_id)
        node.unarchive()
        self._repository.save_node(project_id, node)

    def delete_experiment(self, project_id: str, node_id: str) -> list[str]:
        """UC-05 delete / SD-05 / INV-08 / PR-08: children move to the deleted node's parents and are saved."""
        graph = self._graph(project_id)
        children = graph.remove_node(node_id)
        self._repository.delete_node(project_id, node_id)
        for child_id in children:
            self._repository.save_node(project_id, graph.get(child_id))
        return children

    # ================================================================== UC-06 Search Experiments
    def search(self, project_id: str, text: str) -> list[ExperimentNode]:
        """UC-06 / SD-06: parse the search-bar text and evaluate it over the project's graph.

        ``best:<metric>`` / ``max:`` / ``min:`` keep only the best experiment(s) (UC-06 R1-R3).
        """
        return self._graph(project_id).search(SearchQuery.parse(text))

    def parse_search(self, text: str) -> SearchQuery:
        """UC-06 step 2 for the UI: the parsed query, read-only (e.g. which metrics to show on the boxes)."""
        return SearchQuery.parse(text)

    # ================================================================== helpers
    def _graph(self, project_id: str) -> ExperimentGraph:
        """UC-04 2b / INV-16: the graph of one project (ProjectNotFoundError if unknown)."""
        return self.get_project(project_id).graph

    def _new_project_id(self, name: str) -> str:
        """UC-04 step 2 / INV-15: folder-safe slug of the first name (``Leaf disease`` → ``leaf-disease``), made unique."""
        text = name if isinstance(name, str) else ""
        slug = "".join(ch if ch.isascii() and ch.isalnum() else "-" for ch in text.lower())
        slug = "-".join(part for part in slug.split("-") if part)[:40] or "project"
        candidate, counter = slug, 2
        while candidate in self._projects:
            candidate, counter = f"{slug}-{counter}", counter + 1
        return candidate

    def _require_unique_name(self, name: str, exclude: str | None = None) -> None:
        """UC-04 2a / INV-15: project names are unique ignoring case (exclude = the project being renamed)."""
        if not isinstance(name, str):
            return
        if any(p.name.casefold() == name.casefold() and p.project_id != exclude for p in self._projects.values()):
            raise ValidationError(f"a project named {name!r} already exists")

    @staticmethod
    def _coerce(value: Any) -> Any:
        """UC-01 step 3: raw UI text → typed value (``"0.001"`` → 0.001); non-text values pass through."""
        return parse_scalar(value) if isinstance(value, str) else value
