"""TC-46 … TC-54: Markdown + YAML frontmatter persistence (07_test_plan.md §3.5)."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest
import yaml

from src.domain import (
    EditNotAllowedError,
    ExperimentNode,
    NodeStatus,
    NodeStorageRepository,
    NotebookService,
    ValidationError,
)

from .conftest import P

FIELDS = (
    "node_id", "title", "status", "created_at", "executed_at", "parameters", "results", "result_template",
    "result_table", "result_notes", "notes", "attachments", "archived", "parent_ids",
)


def rich_node() -> ExperimentNode:
    return ExperimentNode(
        "exp_0007",
        "Résumé: ViT × CNN fusion",
        status=NodeStatus.COMPLETED,
        parameters={"lr": 0.001, "layers": [64, 128], "optimizer": "adam", "augment": True},
        results={"accuracy": 0.931, "f1": 0.9},
        result_template="Classification",
        result_table="| class | f1 |\n|---|---|\n| cat | 0.91 |\n",
        result_notes="Better than baseline.\nSecond line.",
        notes="# Setup\n\nLoss: $$L = -\\sum y \\log \\hat y$$\n\n---\n\nEnd.",
        attachments=["loss.png"],
        archived=True,
        parent_ids=["exp_0001", "exp_0002"],
        created_at=datetime(2026, 12, 1, 9, 30, tzinfo=timezone.utc),
        executed_at=datetime(2026, 12, 2, 17, 0, tzinfo=timezone.utc),
    )


def test_tc_46_round_trip_preserves_every_field(repo):
    original = rich_node()
    loaded = repo.from_markdown(repo.to_markdown(original))
    for field in FIELDS:
        assert getattr(loaded, field) == getattr(original, field), field


def test_tc_47_file_is_human_readable_yaml_frontmatter(repo):
    path = repo.save_node(P, rich_node())
    text = path.read_text(encoding="utf-8")
    assert path == repo.root / "projects" / P / "nodes" / "exp_0007.md"
    assert text.startswith("---\n")
    front_text, body = text[4:].split("\n---\n", 1)
    front = yaml.safe_load(front_text)
    assert list(front) == [
        "node_id", "title", "status", "archived", "created_at", "executed_at", "parent_ids", "parameters",
        "result_template", "results", "result_table", "result_notes", "attachments",
    ]
    assert "child_ids" not in front
    assert front["status"] == "COMPLETED"
    assert "result_table: |" in text  # multi-line text is written as a readable block
    assert "Résumé" in text  # unicode is not escaped
    assert body.lstrip("\n").startswith("# Setup")


def test_tc_48_reload_preserves_edges_status_and_locks(service, repo):
    a = service.create_experiment(P, "A", {"lr": "0.1"})
    b = service.create_experiment(P, "B", {}, [a.node_id])
    c = service.create_experiment(P, "C", {}, [a.node_id, b.node_id])
    service.start_experiment(P, a.node_id)
    service.record_metric(P, a.node_id, "accuracy", 0.8)
    service.complete_experiment(P, a.node_id)

    graph = repo.load_graph(P)
    assert sorted(graph.edges()) == sorted([(a.node_id, b.node_id), (a.node_id, c.node_id), (b.node_id, c.node_id)])
    reloaded_a = graph.get(a.node_id)
    assert reloaded_a.status is NodeStatus.COMPLETED
    assert sorted(reloaded_a.child_ids) == sorted([b.node_id, c.node_id])
    with pytest.raises(EditNotAllowedError):
        reloaded_a.set_parameter("lr", 0.2)


def test_tc_49_delete_node_removes_file_and_attachments(repo):
    node = ExperimentNode("exp_0001", "A")
    path = repo.save_node(P, node)
    repo.save_attachment(P, "exp_0001", "plot.png", b"png")
    folder = repo.root / "projects" / P / "attachments" / "exp_0001"
    assert path.exists() and folder.exists()
    repo.delete_node(P, "exp_0001")
    assert not path.exists() and not folder.exists()


def test_tc_50_attachment_names_are_sanitised_and_unique(repo):
    first = repo.save_attachment(P, "exp_0001", "../../evil/plot.png", b"1")
    second = repo.save_attachment(P, "exp_0001", "plot.png", b"2")
    third = repo.save_attachment(P, "exp_0001", "C:\\Users\\me\\plot.png", b"3")
    assert (first, second, third) == ("plot.png", "plot_1.png", "plot_2.png")
    assert repo.attachment_path(P, "exp_0001", "plot_1.png").read_bytes() == b"2"
    assert not (repo.root / "evil").exists()
    repo.delete_attachment(P, "exp_0001", "plot.png")
    assert not repo.attachment_path(P, "exp_0001", "plot.png").exists()
    with pytest.raises(ValidationError):
        repo.save_attachment(P, "exp_0001", "  ", b"x")
    with pytest.raises(ValidationError):
        repo.node_path(P, "../escape")


def test_tc_51_templates_default_and_custom(repo):
    templates = repo.load_templates()
    assert (repo.root / "notebook.yaml").exists()
    assert [t.name for t in templates] == ["Classification", "Regression", "Training run"]
    assert templates[0].metric_names == ("accuracy", "precision", "recall", "f1")
    assert templates[0].missing_metrics({"accuracy": 0.9}) == ["precision", "recall", "f1"]

    (repo.root / "notebook.yaml").write_text(
        "result_templates:\n  - name: Detection\n    metrics: [mAP, iou]\n", encoding="utf-8"
    )
    custom = repo.load_templates()
    assert [(t.name, t.metric_names) for t in custom] == [("Detection", ("mAP", "iou"))]


@pytest.mark.parametrize(
    "text",
    [
        "no frontmatter here",
        "---\nnode_id: exp_0001\ntitle: [unclosed\n---\n",
        "---\nnode_id: exp_0001\ntitle: A\nstatus: COMPLETED\nresults: {}\n---\n",
        "---\nnode_id: exp_0001\ntitle: A\nstatus: DONE\n---\n",
        "---\nnode_id: exp_0001\nstatus: PLANNED\n---\n",
        "---\nnode_id: exp_0001\ntitle: A\nstatus: PLANNED\n",
        "---\n- just\n- a list\n---\n",
    ],
)
def test_tc_52_corrupt_files_are_rejected(repo, text):
    with pytest.raises(ValidationError):
        repo.from_markdown(text)
    nodes = repo.root / "projects" / P / "nodes"
    nodes.mkdir(parents=True, exist_ok=True)
    (nodes / "exp_0001.md").write_text(text, encoding="utf-8")
    with pytest.raises(ValidationError, match="exp_0001.md"):
        repo.load_graph(P)


def test_tc_53_atomic_save_leaves_no_temp_files(repo):
    node = ExperimentNode("exp_0001", "A")
    for i in range(3):
        node.set_notes(f"version {i}")
        repo.save_node(P, node)
    files = sorted(p.name for p in (repo.root / "projects" / P / "nodes").iterdir())
    assert files == ["exp_0001.md"]
    assert repo.load_graph(P).get("exp_0001").notes == "version 2"


def test_tc_54_project_yaml(tmp_path):
    repo = NodeStorageRepository(tmp_path / "nb")
    service = NotebookService(repo)
    project = service.create_project("Leaf disease", "line one\nline two")
    path = tmp_path / "nb" / "projects" / project.project_id / "project.yaml"
    text = path.read_text(encoding="utf-8")
    assert "description: |" in text  # readable block, not an escaped one-liner
    data = yaml.safe_load(text)
    assert data == {
        "project_id": "leaf-disease",
        "name": "Leaf disease",
        "description": "line one\nline two",
        "archived": False,
        "created_at": data["created_at"],
    }
    assert NotebookService(repo).get_project("leaf-disease").description == "line one\nline two"
    path.write_text("project_id: elsewhere\nname: X\n", encoding="utf-8")
    with pytest.raises(ValidationError, match="does not match"):
        NotebookService(repo)
