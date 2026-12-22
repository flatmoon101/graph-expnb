"""Shared fixtures (07_test_plan.md §2). Everything runs offline on tmp_path."""
from __future__ import annotations

import pytest

from src.domain import ExperimentGraph, ExperimentNode, NodeStorageRepository, NotebookService


@pytest.fixture
def node() -> ExperimentNode:
    return ExperimentNode("exp_0001", "Baseline", parameters={"lr": 0.01, "optimizer": "adam"})


@pytest.fixture
def running_node(node: ExperimentNode) -> ExperimentNode:
    node.start()
    return node


@pytest.fixture
def completed_node(running_node: ExperimentNode) -> ExperimentNode:
    running_node.record_metric("accuracy", 0.91)
    running_node.complete()
    return running_node


@pytest.fixture
def graph() -> ExperimentGraph:
    """Diamond DAG: A → B, A → C, B → D, C → D (D has two parents)."""
    g = ExperimentGraph()
    a = g.create_node("A", {"lr": 0.1, "optimizer": "sgd"})
    b = g.create_node("B", {"lr": 0.01}, [a.node_id])
    c = g.create_node("C", {"lr": 0.001}, [a.node_id])
    g.create_node("D", {"lr": 0.005}, [b.node_id, c.node_id])
    return g


@pytest.fixture
def repo(tmp_path) -> NodeStorageRepository:
    return NodeStorageRepository(tmp_path / "nb")


P = "test"  # project id used by the service-level tests


@pytest.fixture
def service(repo: NodeStorageRepository) -> NotebookService:
    """A notebook with one empty project named "Test" (id ``P``)."""
    svc = NotebookService(repo)
    svc.create_project("Test")
    return svc


def ids(nodes) -> list[str]:
    return [n.node_id for n in nodes]
