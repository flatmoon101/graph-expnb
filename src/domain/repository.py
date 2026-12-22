"""NodeStorageRepository: one Markdown + YAML-frontmatter file per experiment node.

Design: 04_class_diagram.puml (NodeStorageRepository), PR-01 … PR-11, SD-00, SD-05, SD-07.

Layout of a notebook folder (several projects, shared templates)::

    <root>/notebook.yaml                                   result templates, shared by all projects (PR-07)
    <root>/projects/<project_id>/project.yaml              name, description, archived, created_at
    <root>/projects/<project_id>/nodes/<node_id>.md        frontmatter + Markdown notes body (PR-01..03)
    <root>/projects/<project_id>/attachments/<node_id>/…   images, graphs, data files (PR-06)

Only PyYAML ``safe_load`` and ``dump`` with a SafeDumper subclass (the safe_dump writer) are used, never regex (PR-02).
"""
from __future__ import annotations

import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from .errors import ProjectNotFoundError, ValidationError
from .graph import ExperimentGraph
from .node import ExperimentNode
from .project import Project
from .status import NodeStatus
from .templates import ResultTemplate


class NodeStorageRepository:
    """Persists projects and experiments as human-readable files (Service Provider / file-system Interfacer)."""

    @staticmethod
    def _represent_str(dumper: yaml.SafeDumper, data: str) -> yaml.ScalarNode:
        """PR-02: write multi-line strings (result tables, descriptions) as readable ``|`` blocks."""
        style = "|" if "\n" in data else None
        return dumper.represent_scalar("tag:yaml.org,2002:str", data, style=style)

    _DUMPER: type[yaml.SafeDumper] = type("NotebookYamlDumper", (yaml.SafeDumper,), {})
    _DUMPER.add_representer(str, _represent_str)

    def __init__(self, root: str | Path) -> None:
        """SD-00 / PR-01: work in the notebook folder ``root`` (created on the first save)."""
        self._root = Path(root)

    @property
    def root(self) -> Path:
        """PR-01: the notebook folder this repository reads and writes."""
        return self._root

    # ------------------------------------------------------------------ projects
    def list_project_ids(self) -> list[str]:
        """SD-00 / PR-11: ids of the folders under projects/ that have a project.yaml."""
        projects_dir = self._root / "projects"
        if not projects_dir.is_dir():
            return []
        return sorted(p.name for p in projects_dir.iterdir() if (p / "project.yaml").is_file())

    def load_project(self, project_id: str) -> Project:
        """SD-00 / PR-11: read project.yaml (yaml.safe_load) and the project's node files (UC-04 2b if missing)."""
        path = self._project_dir(project_id) / "project.yaml"
        if not path.is_file():
            raise ProjectNotFoundError(f"project {project_id!r} does not exist")
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as exc:
            raise ValidationError(f"{project_id}/project.yaml: invalid YAML ({exc})") from exc
        if not isinstance(data, dict) or data.get("project_id") != project_id:
            raise ValidationError(f"{project_id}/project.yaml: project_id does not match the folder name")
        try:
            return Project(
                project_id,
                data.get("name"),
                description=data.get("description") or "",
                archived=bool(data.get("archived", False)),
                created_at=self._parse_time(data.get("created_at")),
                graph=self.load_graph(project_id),
            )
        except (TypeError, ValueError) as exc:
            raise ValidationError(f"{project_id}/project.yaml: {exc}") from exc

    def save_project(self, project: Project) -> Path:
        """UC-04 steps 1-2, 1a, 1c, 1d / PR-05, PR-11: write project.yaml atomically."""
        folder = self._project_dir(project.project_id)
        folder.mkdir(parents=True, exist_ok=True)
        data = {
            "project_id": project.project_id,
            "name": project.name,
            "description": project.description,
            "archived": project.archived,
            "created_at": project.created_at.isoformat(),
        }
        text = yaml.dump(data, Dumper=self._DUMPER, sort_keys=False, allow_unicode=True, default_flow_style=False)
        self._atomic_write(folder / "project.yaml", text.encode("utf-8"))
        return folder / "project.yaml"

    def delete_project(self, project_id: str) -> None:
        """UC-04 1e / PR-08: remove the whole project folder."""
        shutil.rmtree(self._project_dir(project_id), ignore_errors=True)

    # ------------------------------------------------------------------ graph
    def load_graph(self, project_id: str) -> ExperimentGraph:
        """SD-00 / PR-04, PR-10: read every node file of one project and build its graph; errors name the file."""
        nodes: list[ExperimentNode] = []
        nodes_dir = self._project_dir(project_id) / "nodes"
        if nodes_dir.is_dir():
            for path in sorted(nodes_dir.glob("*.md")):
                try:
                    node = self.from_markdown(path.read_text(encoding="utf-8"))
                except ValidationError as exc:
                    raise ValidationError(f"{project_id}/{path.name}: {exc}") from exc
                if node.node_id != path.stem:
                    raise ValidationError(
                        f"{project_id}/{path.name}: node_id {node.node_id!r} does not match the file name"
                    )
                nodes.append(node)
        return ExperimentGraph(nodes)

    def save_node(self, project_id: str, node: ExperimentNode) -> Path:
        """PR-05: write ``nodes/<id>.md`` of the project atomically (temporary file, then os.replace)."""
        path = self.node_path(project_id, node.node_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._atomic_write(path, self.to_markdown(node).encode("utf-8"))
        return path

    def delete_node(self, project_id: str, node_id: str) -> None:
        """UC-05 delete step 4 / PR-08: remove the node file and its attachment folder."""
        self.node_path(project_id, node_id).unlink(missing_ok=True)
        shutil.rmtree(self._attachment_dir(project_id, node_id), ignore_errors=True)

    def node_path(self, project_id: str, node_id: str) -> Path:
        """PR-01: ``<root>/projects/<project_id>/nodes/<node_id>.md`` (path separators are rejected)."""
        return self._project_dir(project_id) / "nodes" / f"{self._safe_id(node_id)}.md"

    # ------------------------------------------------------------------ (de)serialisation
    def to_markdown(self, node: ExperimentNode) -> str:
        """PR-02/PR-03: YAML frontmatter (no child_ids, PR-04) followed by the Markdown notes body."""
        front: dict[str, Any] = {
            "node_id": node.node_id,
            "title": node.title,
            "status": node.status.value,
            "archived": node.archived,
            "created_at": node.created_at.isoformat(),
            "executed_at": node.executed_at.isoformat() if node.executed_at else None,
            "parent_ids": node.parent_ids,
            "parameters": node.parameters,
            "result_template": node.result_template,
            "results": node.results,
            "result_table": node.result_table,
            "result_notes": node.result_notes,
            "attachments": node.attachments,
        }
        header = yaml.dump(front, Dumper=self._DUMPER, sort_keys=False, allow_unicode=True, default_flow_style=False)
        return f"---\n{header}---\n\n{node.notes}"

    def from_markdown(self, text: str) -> ExperimentNode:
        """PR-02/PR-10: parse frontmatter with yaml.safe_load and re-validate through the constructor."""
        lines = text.replace("\r\n", "\n").split("\n")
        if not lines or lines[0].strip() != "---":
            raise ValidationError("missing YAML frontmatter (file must start with ---)")
        try:
            end = lines.index("---", 1)
        except ValueError:
            raise ValidationError("YAML frontmatter is not closed with ---") from None
        try:
            front = yaml.safe_load("\n".join(lines[1:end])) or {}
        except yaml.YAMLError as exc:
            raise ValidationError(f"invalid YAML frontmatter: {exc}") from exc
        if not isinstance(front, dict):
            raise ValidationError("YAML frontmatter must be a mapping")
        missing = [key for key in ("node_id", "title", "status") if key not in front]
        if missing:
            raise ValidationError(f"frontmatter is missing {', '.join(missing)}")
        body = "\n".join(lines[end + 1:])
        if body.startswith("\n"):
            body = body[1:]
        try:
            return ExperimentNode(
                str(front["node_id"]),
                front["title"],
                status=NodeStatus(str(front["status"]).upper()),
                parameters=front.get("parameters") or {},
                results=front.get("results") or {},
                result_template=front.get("result_template"),
                result_table=front.get("result_table") or "",
                result_notes=front.get("result_notes") or "",
                notes=body,
                attachments=[str(a) for a in front.get("attachments") or []],
                archived=bool(front.get("archived", False)),
                parent_ids=[str(p) for p in front.get("parent_ids") or []],
                created_at=self._parse_time(front.get("created_at")),
                executed_at=self._parse_time(front.get("executed_at")),
            )
        except (TypeError, ValueError, AttributeError) as exc:
            raise ValidationError(f"malformed frontmatter: {exc}") from exc

    # ------------------------------------------------------------------ templates
    def load_templates(self) -> list[ResultTemplate]:
        """PR-07: read ``notebook.yaml``; create it with ResultTemplate.defaults() on first use."""
        path = self._root / "notebook.yaml"
        if not path.exists():
            data = {
                "result_templates": [
                    {"name": t.name, "description": t.description, "metrics": list(t.metric_names)}
                    for t in ResultTemplate.defaults()
                ]
            }
            path.parent.mkdir(parents=True, exist_ok=True)
            text = "# Result templates: edit freely, then restart the app.\n" + yaml.dump(
                data, Dumper=self._DUMPER, sort_keys=False, allow_unicode=True
            )
            self._atomic_write(path, text.encode("utf-8"))
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            templates = [
                ResultTemplate(
                    str(entry["name"]).strip(),
                    tuple(str(m).strip() for m in entry.get("metrics") or []),
                    str(entry.get("description") or ""),
                )
                for entry in data.get("result_templates") or []
            ]
        except (yaml.YAMLError, AttributeError, KeyError, TypeError) as exc:
            raise ValidationError(f"notebook.yaml: invalid result_templates ({exc})") from exc
        if any(not t.name for t in templates):
            raise ValidationError("notebook.yaml: every result template needs a name")
        return templates

    # ------------------------------------------------------------------ attachments
    def save_attachment(self, project_id: str, node_id: str, filename: str, data: bytes) -> str:
        """UC-03 step 6, 6a / PR-06: store under a safe base name; duplicates get ``_1``, ``_2`` suffixes."""
        name = self._safe_filename(filename)
        folder = self._attachment_dir(project_id, node_id)
        folder.mkdir(parents=True, exist_ok=True)
        stem, suffix = Path(name).stem, Path(name).suffix
        candidate, counter = name, 1
        while (folder / candidate).exists():
            candidate = f"{stem}_{counter}{suffix}"
            counter += 1
        self._atomic_write(folder / candidate, data)
        return candidate

    def delete_attachment(self, project_id: str, node_id: str, filename: str) -> None:
        """PR-06: remove one attachment file (missing files are ignored)."""
        self.attachment_path(project_id, node_id, filename).unlink(missing_ok=True)

    def attachment_path(self, project_id: str, node_id: str, filename: str) -> Path:
        """UC-03 step 6 / PR-06: where an attachment of a node is stored."""
        return self._attachment_dir(project_id, node_id) / self._safe_filename(filename)

    # ------------------------------------------------------------------ private helpers
    def _project_dir(self, project_id: str) -> Path:
        return self._root / "projects" / self._safe_id(project_id)

    def _attachment_dir(self, project_id: str, node_id: str) -> Path:
        return self._project_dir(project_id) / "attachments" / self._safe_id(node_id)

    @staticmethod
    def _safe_id(identifier: str) -> str:
        """PR-01 / PR-06: an id used in a path must not contain a path separator or be . or .."""
        if (
            not isinstance(identifier, str)
            or not identifier
            or any(sep in identifier for sep in ("/", "\\"))
            or identifier in (".", "..")
        ):
            raise ValidationError(f"invalid id {identifier!r}")
        return identifier

    @staticmethod
    def _safe_filename(filename: str) -> str:
        """UC-03 6a / PR-06: keep only the base name; an empty name is refused."""
        name = Path(str(filename).replace("\\", "/")).name.strip()
        if not name or name in (".", ".."):
            raise ValidationError("attachment needs a file name")
        return name

    @staticmethod
    def _parse_time(value: Any) -> datetime | None:
        if value is None or value == "":
            return None
        if isinstance(value, datetime):
            return value
        return datetime.fromisoformat(str(value))

    @staticmethod
    def _atomic_write(path: Path, data: bytes) -> None:
        """PR-05: write to a temporary file, then replace the target, so a half-written file never wins."""
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, path)
