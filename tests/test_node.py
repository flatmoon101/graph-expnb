"""TC-01 … TC-16: ExperimentNode state machine and guards G1–G4, G6 (07_test_plan.md §3.1)."""
from __future__ import annotations

import math
from datetime import datetime, timezone

import pytest

from src.domain import (
    EditNotAllowedError,
    ExperimentNode,
    InvalidTransitionError,
    MissingResultsError,
    NodeStatus,
    ValidationError,
)


def make(status: NodeStatus) -> ExperimentNode:
    """A node driven through legal transitions into ``status``."""
    n = ExperimentNode("exp_0001", "Baseline", parameters={"lr": 0.01})
    if status is NodeStatus.PLANNED:
        return n
    n.start()
    if status is NodeStatus.IN_PROGRESS:
        return n
    if status is NodeStatus.COMPLETED:
        n.record_metric("accuracy", 0.9)
        n.complete()
    else:
        n.abandon()
    return n


def test_tc_01_new_node_defaults(node):
    assert node.status is NodeStatus.PLANNED
    assert node.results == {}
    assert node.executed_at is None
    assert node.created_at is not None
    assert node.parent_ids == [] and node.child_ids == []


def test_tc_02_start_from_planned(node):
    node.start()
    assert node.status is NodeStatus.IN_PROGRESS


def test_tc_03_complete_with_metric(running_node):
    running_node.record_metric("accuracy", 0.93)
    running_node.complete()
    assert running_node.status is NodeStatus.COMPLETED
    assert running_node.executed_at is not None


def test_tc_04_complete_without_metric_raises(running_node):
    with pytest.raises(MissingResultsError):
        running_node.complete()
    assert running_node.status is NodeStatus.IN_PROGRESS
    assert running_node.executed_at is None


# 05_state_diagram.puml: the only allowed moves (no final status).
ALLOWED = {
    NodeStatus.PLANNED: {NodeStatus.IN_PROGRESS, NodeStatus.ABANDONED},
    NodeStatus.IN_PROGRESS: {NodeStatus.COMPLETED, NodeStatus.ABANDONED, NodeStatus.PLANNED},
    NodeStatus.COMPLETED: {NodeStatus.IN_PROGRESS, NodeStatus.ABANDONED},
    NodeStatus.ABANDONED: {NodeStatus.IN_PROGRESS, NodeStatus.PLANNED},
}


@pytest.mark.parametrize(
    ("status", "event"),
    [
        (NodeStatus.PLANNED, "complete"),
        (NodeStatus.PLANNED, "reopen"),
        (NodeStatus.PLANNED, "replan"),
        (NodeStatus.IN_PROGRESS, "start"),
        (NodeStatus.IN_PROGRESS, "reopen"),
        (NodeStatus.COMPLETED, "start"),
        (NodeStatus.COMPLETED, "complete"),
        (NodeStatus.COMPLETED, "replan"),
        (NodeStatus.ABANDONED, "start"),
        (NodeStatus.ABANDONED, "complete"),
        (NodeStatus.ABANDONED, "abandon"),
    ],
)
def test_tc_05_illegal_transitions(status, event):
    n = make(status)
    before = (n.parameters, n.results, n.executed_at)
    with pytest.raises(InvalidTransitionError) as info:
        getattr(n, event)()
    assert n.status is status
    assert info.value.current is status
    assert (n.parameters, n.results, n.executed_at) == before
    # The transition table itself matches the state diagram, pair by pair.
    for source in NodeStatus:
        for target in NodeStatus:
            assert source.can_transition_to(target) is (target in ALLOWED[source]), (source, target)


def test_tc_06_abandon_and_reopen_keep_metrics():
    planned = make(NodeStatus.PLANNED)
    planned.abandon()
    assert planned.status is NodeStatus.ABANDONED

    running = make(NodeStatus.IN_PROGRESS)
    running.record_metric("loss", 1.5)
    running.abandon()
    assert running.status is NodeStatus.ABANDONED
    running.reopen()
    assert running.status is NodeStatus.IN_PROGRESS
    assert running.results == {"loss": 1.5}

    finished = make(NodeStatus.COMPLETED)
    finished.abandon()
    assert finished.status is NodeStatus.ABANDONED
    assert finished.results == {"accuracy": 0.9}

    # Reopen a COMPLETED experiment to correct it: results and the old completion time are kept,
    # and completing again sets a new completion time.
    old_time = datetime(2020, 1, 1, tzinfo=timezone.utc)
    done = ExperimentNode("exp_0002", "Done", status=NodeStatus.COMPLETED, results={"accuracy": 0.8},
                          executed_at=old_time)
    done.reopen()
    assert done.status is NodeStatus.IN_PROGRESS
    assert done.results == {"accuracy": 0.8}
    assert done.executed_at == old_time
    done.record_metric("accuracy", 0.85)
    done.complete()
    assert done.status is NodeStatus.COMPLETED
    assert done.executed_at > old_time


@pytest.mark.parametrize("status", [NodeStatus.COMPLETED, NodeStatus.ABANDONED])
def test_tc_07_parameters_locked_after_completion_or_abandon(status):
    n = make(status)
    with pytest.raises(EditNotAllowedError):
        n.set_parameter("lr", 0.5)
    with pytest.raises(EditNotAllowedError):
        n.set_parameter("new_key", 1)
    with pytest.raises(EditNotAllowedError):
        n.remove_parameter("lr")
    assert n.parameters == {"lr": 0.01}


@pytest.mark.parametrize("status", [NodeStatus.PLANNED, NodeStatus.IN_PROGRESS])
def test_tc_08_parameters_editable_while_planned_or_running(status):
    n = make(status)
    n.set_parameter("batch_size", 32)
    n.set_parameter("lr", 0.02)
    n.remove_parameter("batch_size")
    assert n.parameters == {"lr": 0.02}
    with pytest.raises(ValidationError):
        n.set_parameter("  ", 1)
    with pytest.raises(ValidationError):
        n.remove_parameter("missing")


@pytest.mark.parametrize("status", [NodeStatus.PLANNED, NodeStatus.COMPLETED, NodeStatus.ABANDONED])
def test_tc_09_results_only_editable_in_progress(status):
    n = make(status)
    before = n.results
    for edit in (
        lambda: n.record_metric("f1", 0.8),
        lambda: n.remove_metric("accuracy"),
        lambda: n.set_result_table("| a | b |"),
        lambda: n.set_result_template("Classification"),
    ):
        with pytest.raises(EditNotAllowedError):
            edit()
    assert n.results == before
    assert n.result_table == "" and n.result_template is None


def test_tc_10_metric_values_must_be_finite_numbers(running_node):
    running_node.record_metric("accuracy", "0.93")
    running_node.record_metric("epochs", 10)
    assert running_node.results == {"accuracy": 0.93, "epochs": 10.0}
    for bad in ("high", True, math.nan, math.inf, None, ""):
        with pytest.raises(ValidationError):
            running_node.record_metric("bad", bad)
    assert "bad" not in running_node.results


def test_tc_11_explanatory_fields_editable_after_completion(completed_node):
    completed_node.set_notes("We used $\\alpha = 0.1$.")
    completed_node.set_result_notes("Converged after 3 epochs")
    completed_node.add_attachment("loss.png")
    completed_node.rename("Baseline (final)")
    completed_node.archive()
    assert completed_node.notes == "We used $\\alpha = 0.1$."
    assert completed_node.result_notes == "Converged after 3 epochs"
    assert completed_node.attachments == ["loss.png"]
    assert completed_node.title == "Baseline (final)"
    assert completed_node.archived is True
    completed_node.remove_attachment("loss.png")
    completed_node.unarchive()
    assert completed_node.attachments == [] and completed_node.archived is False


@pytest.mark.parametrize("bad_title", ["", "   ", None])
def test_tc_12_title_must_not_be_empty(bad_title, node):
    with pytest.raises(ValidationError):
        ExperimentNode("exp_0009", bad_title)
    with pytest.raises(ValidationError):
        node.rename(bad_title)
    assert node.title == "Baseline"


def test_tc_13_inconsistent_stored_state_is_rejected():
    with pytest.raises(ValidationError):
        ExperimentNode("exp_0001", "Corrupt", status=NodeStatus.COMPLETED, results={})
    with pytest.raises(ValidationError, match="INV-13"):
        ExperimentNode("exp_0001", "Corrupt", status=NodeStatus.PLANNED, results={"acc": 0.5})
    with pytest.raises(ValidationError, match="INV-13"):
        ExperimentNode("exp_0001", "Corrupt", status=NodeStatus.PLANNED, result_table="| a |")
    ok = ExperimentNode("exp_0001", "Fine", status=NodeStatus.COMPLETED, results={"acc": 0.5})
    assert ok.status is NodeStatus.COMPLETED


def test_tc_14_returned_collections_are_copies(completed_node):
    completed_node.parameters["lr"] = 999
    completed_node.results["accuracy"] = 0.0
    completed_node.attachments.append("x.png")
    completed_node.parent_ids.append("exp_9999")
    assert completed_node.parameters == {"lr": 0.01, "optimizer": "adam"}
    assert completed_node.results == {"accuracy": 0.91}
    assert completed_node.attachments == []
    assert completed_node.parent_ids == []


@pytest.mark.parametrize("source", [NodeStatus.IN_PROGRESS, NodeStatus.ABANDONED])
def test_tc_15_replan_with_nothing_recorded(source):
    n = make(NodeStatus.IN_PROGRESS)
    n.set_result_template("Classification")
    if source is NodeStatus.ABANDONED:
        n.abandon()
    n.replan()
    assert n.status is NodeStatus.PLANNED
    assert n.result_template is None
    assert n.executed_at is None
    n.set_parameter("lr", 0.5)  # parameters stay editable in PLANNED
    assert n.parameters["lr"] == 0.5
    n.start()  # and the experiment can be started again
    assert n.status is NodeStatus.IN_PROGRESS


@pytest.mark.parametrize("source", [NodeStatus.IN_PROGRESS, NodeStatus.ABANDONED])
@pytest.mark.parametrize("record", ["metric", "table"])
def test_tc_16_replan_blocked_while_results_recorded(record, source):
    n = make(NodeStatus.IN_PROGRESS)
    if record == "metric":
        n.record_metric("accuracy", 0.8)
    else:
        n.set_result_table("| a |\n|---|\n| 1 |")
    if source is NodeStatus.ABANDONED:
        n.abandon()
    before = (n.results, n.result_table)
    with pytest.raises(InvalidTransitionError, match="remove the recorded"):
        n.replan()
    assert n.status is source
    assert (n.results, n.result_table) == before
    if source is NodeStatus.ABANDONED:
        n.reopen()  # results can only be removed while IN_PROGRESS (G3)
    if record == "metric":
        n.remove_metric("accuracy")
    else:
        n.set_result_table("")
    n.replan()
    assert n.status is NodeStatus.PLANNED
