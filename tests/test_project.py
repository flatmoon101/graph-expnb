"""TC-33 … TC-35: Project entity, project operations and isolation (07_test_plan.md §3.3)."""
from __future__ import annotations

import pytest

from src.domain import (
    NodeNotFoundError,
    NotebookService,
    Project,
    ProjectNotFoundError,
    ValidationError,
)

from .conftest import P, ids


def test_tc_33_project_entity_validation_and_commands():
    project = Project("leaf-disease", "  Leaf disease  ", description="PlantVillage")
    assert project.name == "Leaf disease" and project.graph.nodes() == []
    project.rename("Plant pathology")
    project.set_description("## Goal\nClassify 38 classes")
    project.archive()
    assert (project.project_id, project.name, project.archived) == ("leaf-disease", "Plant pathology", True)
    project.unarchive()
    assert project.archived is False
    for bad_id in ("", "Leaf Disease", "../x", "a/b", "ünï"):
        with pytest.raises(ValidationError):
            Project(bad_id, "ok")
    with pytest.raises(ValidationError):
        Project("ok", "   ")
    with pytest.raises(ValidationError):
        project.rename("")
    assert project.name == "Plant pathology"


def test_tc_34_project_operations_through_service(service, repo):
    leaf = service.create_project("Leaf disease classification", "PlantVillage, 38 classes")
    stock = service.create_project("Stock forecasting")
    assert (leaf.project_id, stock.project_id) == ("leaf-disease-classification", "stock-forecasting")
    with pytest.raises(ValidationError):
        service.create_project("stock FORECASTING")  # names are unique, case-insensitive
    with pytest.raises(ValidationError):
        service.rename_project(leaf.project_id, "Stock forecasting")
    service.rename_project(leaf.project_id, "Plant pathology")
    service.set_project_description(stock.project_id, "Daily close, S&P 500")
    service.archive_project(stock.project_id)
    assert [p.project_id for p in service.list_projects()] == [P, leaf.project_id]
    assert stock.project_id in [p.project_id for p in service.list_projects(include_archived=True)]

    again = NotebookService.open(repo.root)
    assert again.get_project(leaf.project_id).name == "Plant pathology"
    assert again.get_project(leaf.project_id).description == "PlantVillage, 38 classes"
    assert again.get_project(stock.project_id).archived is True
    again.unarchive_project(stock.project_id)
    again.delete_project(stock.project_id)
    assert not (repo.root / "projects" / stock.project_id).exists()
    with pytest.raises(ProjectNotFoundError):
        again.get_project(stock.project_id)
    with pytest.raises(ProjectNotFoundError):
        again.create_experiment(stock.project_id, "orphan")
    with pytest.raises(ValidationError):
        again.create_project("  ")


def test_tc_35_projects_are_isolated(service):
    other = service.create_project("Stock forecasting").project_id
    a = service.create_experiment(P, "Leaf baseline")
    b = service.create_experiment(other, "LSTM baseline")
    assert a.node_id == b.node_id == "exp_0001"  # ids restart per project
    service.start_experiment(other, b.node_id)
    assert service.get_experiment(P, a.node_id).title == "Leaf baseline"
    assert ids(service.search(P, "lstm")) == []
    assert ids(service.search(other, "lstm")) == ["exp_0001"]
    with pytest.raises(NodeNotFoundError):
        service.create_experiment(P, "cross-project", parent_ids=["exp_0002"])
