"""TC-55 … TC-64: NotebookService use-case integration on tmp_path (07_test_plan.md §3.6)."""
from __future__ import annotations

import pytest
import yaml

from src.domain import (
    CycleDetectedError,
    EditNotAllowedError,
    InvalidTransitionError,
    MissingResultsError,
    NodeNotFoundError,
    NodeStatus,
    NotebookService,
    ValidationError,
)

from .conftest import P, ids


def restart(service: NotebookService) -> NotebookService:
    """Simulate closing and reopening the app on the same folder."""
    return NotebookService.open(service._repository.root)


def test_tc_55_plan_experiment_persists_typed_parameters(service, repo):
    node = service.create_experiment(P, "Baseline", {"lr": "0.001", "optimizer": "adam", "epochs": "20", "aug": "true"})
    assert repo.node_path(P, node.node_id).exists()
    again = restart(service).get_experiment(P, node.node_id)
    assert again.parameters == {"lr": 0.001, "optimizer": "adam", "epochs": 20, "aug": True}
    assert again.status is NodeStatus.PLANNED


def test_tc_56_branch_writes_only_the_child_file(service, repo):
    parent = service.create_experiment(P, "Parent", {"lr": 0.1, "optimizer": "sgd"})
    parent_bytes = repo.node_path(P, parent.node_id).read_bytes()
    child = service.branch_experiment(P, parent.node_id, "Child", ["optimizer"])
    assert repo.node_path(P, parent.node_id).read_bytes() == parent_bytes
    reloaded = restart(service)
    assert reloaded.get_experiment(P, child.node_id).parameters == {"optimizer": "sgd"}
    assert reloaded.get_experiment(P, parent.node_id).child_ids == [child.node_id]


def test_tc_57_full_lifecycle_through_service(service):
    nid = service.create_experiment(P, "Run", {"lr": 0.01}).node_id
    with pytest.raises(EditNotAllowedError):
        service.record_metric(P, nid, "accuracy", 0.9)
    service.start_experiment(P, nid)
    with pytest.raises(MissingResultsError):
        service.complete_experiment(P, nid)
    assert restart(service).get_experiment(P, nid).status is NodeStatus.IN_PROGRESS

    service.set_result_template(P, nid, "Classification")
    service.record_metric(P, nid, "accuracy", "0.94")
    service.set_result_table(P, nid, "| a | b |\n| 1 | 2 |")
    service.set_result_notes(P, nid, "good")
    service.set_notes(P, nid, "$E = mc^2$")
    service.set_parameter(P, nid, "batch", "64")
    service.complete_experiment(P, nid)
    with pytest.raises(EditNotAllowedError):
        service.set_parameter(P, nid, "lr", "0.5")
    first_completion = service.get_experiment(P, nid).executed_at

    service.reopen_experiment(P, nid)  # UC-03 7b: correct a finished result
    assert restart(service).get_experiment(P, nid).status is NodeStatus.IN_PROGRESS
    service.record_metric(P, nid, "accuracy", "0.95")
    service.complete_experiment(P, nid)

    node = restart(service).get_experiment(P, nid)
    assert node.status is NodeStatus.COMPLETED
    assert node.results == {"accuracy": 0.95}
    assert node.executed_at >= first_completion
    assert node.parameters == {"lr": 0.01, "batch": 64}
    assert node.result_template == "Classification"
    assert node.notes == "$E = mc^2$"
    assert node.executed_at is not None


def test_tc_58_cycle_via_service_changes_no_file(service, repo):
    a = service.create_experiment(P, "A")
    b = service.branch_experiment(P, a.node_id, "B")
    c = service.branch_experiment(P, b.node_id, "C")
    before = {n: repo.node_path(P, n).read_bytes() for n in (a.node_id, b.node_id, c.node_id)}
    with pytest.raises(CycleDetectedError):
        service.link_parent(P, a.node_id, c.node_id)
    assert {n: repo.node_path(P, n).read_bytes() for n in before} == before
    service.link_parent(P, c.node_id, a.node_id)  # extra edge A → C is fine
    assert sorted(restart(service).get_experiment(P, c.node_id).parent_ids) == sorted([a.node_id, b.node_id])
    service.unlink_parent(P, c.node_id, a.node_id)
    assert restart(service).get_experiment(P, c.node_id).parent_ids == [b.node_id]


def test_tc_59_archive_and_delete(service, repo):
    a = service.create_experiment(P, "A")
    b = service.create_experiment(P, "B")
    child = service.create_experiment(P, "Child", {"lr": 0.1}, [a.node_id, b.node_id])
    service.add_attachment(P, a.node_id, "plot.png", b"png")

    service.archive_experiment(P, a.node_id)
    assert a.node_id not in ids(service.list_experiments(P))
    assert a.node_id in ids(service.list_experiments(P, include_archived=True))
    assert a.node_id not in ids(service.search(P, ""))
    assert (a.node_id, child.node_id) not in service.edges(P)
    assert restart(service).get_experiment(P, a.node_id).archived is True
    service.unarchive_experiment(P, a.node_id)
    assert a.node_id in ids(service.list_experiments(P))

    detached = service.delete_experiment(P, a.node_id)
    assert detached == [child.node_id]
    assert not repo.node_path(P, a.node_id).exists()
    assert not (repo.root / "projects" / P / "attachments" / a.node_id).exists()
    reloaded = restart(service).get_experiment(P, child.node_id)
    assert reloaded.parent_ids == [b.node_id]
    assert reloaded.parameters == {"lr": 0.1}


def test_tc_60_search_via_service(service):
    good = service.create_experiment(P, "good")
    weak = service.create_experiment(P, "weak")
    service.create_experiment(P, "planned only")
    for node, acc in ((good, 0.95), (weak, 0.7)):
        service.start_experiment(P, node.node_id)
        service.record_metric(P, node.node_id, "accuracy", acc)
        service.complete_experiment(P, node.node_id)
    assert ids(service.search(P, "status:completed m.accuracy>0.9")) == [good.node_id]
    assert ids(service.search(P, "status:planned")) == ["exp_0003"]


def test_tc_61_unknown_result_template(service):
    nid = service.create_experiment(P, "Run").node_id
    service.start_experiment(P, nid)
    with pytest.raises(ValidationError):
        service.set_result_template(P, nid, "Astrology")
    assert service.get_experiment(P, nid).result_template is None
    service.set_result_template(P, nid, None)


def test_tc_62_domain_errors_propagate_unchanged(service):
    nid = service.create_experiment(P, "Run").node_id
    cases = [
        (NodeNotFoundError, lambda: service.start_experiment(P, "exp_9999")),
        (ValidationError, lambda: service.create_experiment(P, "  ")),
        (ValidationError, lambda: service.search(P, "m.accuracy>>")),
        (InvalidTransitionError, lambda: service.complete_experiment(P, nid)),
        (EditNotAllowedError, lambda: service.set_result_table(P, nid, "x")),
        (CycleDetectedError, lambda: service.link_parent(P, nid, nid)),
        (ValidationError, lambda: service.remove_attachment(P, nid, "missing.png")),
    ]
    for error, call in cases:
        with pytest.raises(error):
            call()


def test_tc_63_replan_via_service_persists(service):
    nid = service.create_experiment(P, "Run", {"lr": 0.01}).node_id
    service.start_experiment(P, nid)
    service.record_metric(P, nid, "accuracy", 0.5)
    with pytest.raises(InvalidTransitionError):
        service.replan_experiment(P, nid)
    assert restart(service).get_experiment(P, nid).status is NodeStatus.IN_PROGRESS
    service.remove_metric(P, nid, "accuracy")
    service.replan_experiment(P, nid)
    reloaded = restart(service).get_experiment(P, nid)
    assert reloaded.status is NodeStatus.PLANNED
    assert reloaded.results == {}


def test_tc_64_delete_and_archive_bubbling_through_service(service, repo):
    root = service.create_experiment(P, "root")
    middle = service.branch_experiment(P, root.node_id, "middle")
    leaf = service.branch_experiment(P, middle.node_id, "leaf")
    service.archive_experiment(P, middle.node_id)
    assert (root.node_id, leaf.node_id) in service.edges(P)
    assert (middle.node_id, leaf.node_id) in service.edges(P, include_archived=True)

    children = service.delete_experiment(P, middle.node_id)
    assert children == [leaf.node_id]
    front = yaml.safe_load(repo.node_path(P, leaf.node_id).read_text().split("---")[1])
    assert front["parent_ids"] == [root.node_id]
    assert NotebookService.open(repo.root).get_experiment(P, leaf.node_id).parent_ids == [root.node_id]
