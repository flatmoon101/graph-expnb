"""TC-36 … TC-45: search language, GraphSearchEngine and best-metric ranking (07_test_plan.md §3.4)."""
from __future__ import annotations

import pytest

from src.domain import Condition, ExperimentGraph, NodeStatus, SearchQuery, ValidationError

from .conftest import ids


@pytest.fixture
def notebook() -> ExperimentGraph:
    """exp_0001 completed acc .95 | exp_0002 completed acc .85 | exp_0003 planned | exp_0004 running | exp_0005 abandoned."""
    g = ExperimentGraph()
    specs = [
        ("ResNet baseline", {"lr": 0.01, "optimizer": "adam"}, 0.95, "complete"),
        ("ResNet small lr", {"lr": 0.001, "optimizer": "sgd"}, 0.85, "complete"),
        ("Transformer plan", {"lr": 0.0001, "optimizer": "adam"}, None, None),
        ("CNN tuning", {"lr": 0.05, "optimizer": "Adam"}, None, "start"),
        ("Failed run", {"lr": 1.0}, None, "abandon"),
    ]
    for title, params, acc, action in specs:
        n = g.create_node(title, params)
        if action in ("complete", "start"):
            n.start()
        if acc is not None:
            n.record_metric("accuracy", acc)
        if action == "complete":
            n.complete()
        if action == "abandon":
            n.abandon()
    g.get("exp_0003").set_notes("resnet is mentioned only in the notes")
    return g


def run(graph, text):
    return ids(graph.search(SearchQuery.parse(text)))


def test_tc_36_filter_by_status(notebook):
    assert run(notebook, "status:planned") == ["exp_0003"]
    assert run(notebook, "status:planned,in_progress") == ["exp_0003", "exp_0004"]
    assert run(notebook, "status:COMPLETED") == ["exp_0001", "exp_0002"]


def test_tc_37_metric_threshold(notebook):
    assert run(notebook, "m.accuracy>0.9") == ["exp_0001"]
    assert run(notebook, "metric.accuracy>=0.85") == ["exp_0001", "exp_0002"]
    assert run(notebook, "status:completed m.Accuracy<0.9") == ["exp_0002"]


def test_tc_38_parameter_range_and_equality(notebook):
    assert run(notebook, "p.lr>=0.001 p.lr<=0.01") == ["exp_0001", "exp_0002"]
    assert run(notebook, "p.optimizer=adam") == ["exp_0001", "exp_0003", "exp_0004"]
    assert run(notebook, "param.optimizer!=adam") == ["exp_0002"]


def test_tc_39_keyword_matches_title_only(notebook):
    assert run(notebook, "resnet") == ["exp_0001", "exp_0002"]
    assert run(notebook, "RESNET small") == ["exp_0002"]
    assert "exp_0003" not in run(notebook, "mentioned")


def test_tc_40_archived_hidden_unless_requested(notebook):
    notebook.get("exp_0001").archive()
    assert "exp_0001" not in run(notebook, "")
    assert "exp_0001" not in run(notebook, "m.accuracy>0.9")
    assert run(notebook, "m.accuracy>0.9 archived:yes") == ["exp_0001"]


@pytest.mark.parametrize("text", ["m.accuracy>>", "m.>0.5", "status:done", "m.acc~3", "p.lr>=", 'title "open', "archived:maybe", "p.lr!3"])
def test_tc_41_malformed_queries(text):
    with pytest.raises(ValidationError):
        SearchQuery.parse(text)


def test_tc_42_missing_or_incomparable_values_do_not_match(notebook):
    assert run(notebook, "m.f1>0.1") == []
    assert run(notebook, "p.optimizer>3") == []
    assert run(notebook, "p.momentum=0.9") == []
    assert Condition("accuracy", ">", 0.5).evaluate(None) is False
    assert Condition("flag", "==", True).evaluate(True) is True
    with pytest.raises(ValidationError):
        Condition("accuracy", "~", 0.5)
    with pytest.raises(ValidationError):
        Condition("", ">", 0.5)
    assert SearchQuery.parse("").statuses == frozenset()
    assert NodeStatus.PLANNED in SearchQuery.parse("status:planned").statuses


def ranked_graph() -> ExperimentGraph:
    """Precision / val_loss / rmse spread over four experiments (exp_0004 running, exp_0005 has no metrics)."""
    g = ExperimentGraph()
    rows = [
        ("A", {"precision": 0.80, "val_loss": 0.40, "rmse": 3.1}, True),
        ("B", {"precision": 0.92, "val_loss": 0.35, "rmse": 2.9}, True),
        ("C", {"precision": 0.92, "val_loss": 0.50}, True),
        ("D", {"precision": 0.99, "val_loss": 0.20, "rmse": 2.5}, False),
        ("E", {}, False),
    ]
    for title, metrics, complete in rows:
        n = g.create_node(title)
        n.start()
        for name, value in metrics.items():
            n.record_metric(name, value)
        if complete:
            n.complete()
    return g


def test_tc_43_best_metric_keeps_the_top_experiment():
    g = ranked_graph()
    assert run(g, "best:precision") == ["exp_0004"]
    assert run(g, "status:completed best:precision") == ["exp_0002", "exp_0003"]  # ties are all kept
    assert run(g, "best:Precision") == ["exp_0004"]  # case-insensitive metric name
    assert run(g, "best:m.precision") == ["exp_0004"]


def test_tc_44_best_direction_for_error_metrics():
    g = ranked_graph()
    assert run(g, "best:val_loss") == ["exp_0004"]  # lower is better for losses / errors
    assert run(g, "status:completed best:rmse") == ["exp_0002"]  # exp_0003 has no rmse: skipped
    assert run(g, "max:val_loss") == ["exp_0003"]  # explicit direction overrides
    assert run(g, "min:precision") == ["exp_0001"]
    assert SearchQuery.parse("best:runtime_s").ranking.direction == "min"
    assert SearchQuery.parse("best:f1").ranking.direction == "max"


def test_tc_45_best_metric_edge_cases():
    g = ranked_graph()
    assert run(g, "best:recall") == []  # nobody recorded it
    assert run(g, "best:precision m.precision<0.95 p.lr=0.1") == []
    query = SearchQuery.parse("best:precision m.recall>0.5 m.precision>0.1")
    assert query.metric_names() == ["precision", "recall"]
    for bad in ("best:", "best:precision max:f1", "min:  "):
        with pytest.raises(ValidationError):
            SearchQuery.parse(bad)
