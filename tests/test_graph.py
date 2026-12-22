"""TC-17 … TC-32: ExperimentGraph DAG structure, G5, delete and archive bubbling (07_test_plan.md §3.2)."""
from __future__ import annotations

import pytest

from src.domain import (
    CycleDetectedError,
    EditNotAllowedError,
    ExperimentGraph,
    ExperimentNode,
    NodeNotFoundError,
    NodeStatus,
    ValidationError,
)


def by_title(graph: ExperimentGraph, title: str) -> ExperimentNode:
    return next(n for n in graph.nodes() if n.title == title)


def test_tc_17_create_node_with_two_parents(graph):
    a, b, c, d = (by_title(graph, t) for t in "ABCD")
    assert d.parent_ids == [b.node_id, c.node_id]
    assert d.node_id in b.child_ids and d.node_id in c.child_ids
    assert set(a.child_ids) == {b.node_id, c.node_id}
    assert d.status is NodeStatus.PLANNED


def test_tc_18_create_node_with_unknown_parent(graph):
    count = len(graph.nodes())
    with pytest.raises(NodeNotFoundError):
        graph.create_node("orphan", parent_ids=["exp_9999"])
    assert len(graph.nodes()) == count


def test_tc_19_branch_inherits_all_parameters_by_default(graph):
    a = by_title(graph, "A")
    a_children_before = a.child_ids
    child = graph.branch(a.node_id, "A-variant")
    assert child.status is NodeStatus.PLANNED
    assert child.parameters == {"lr": 0.1, "optimizer": "sgd"}
    assert child.results == {}
    assert child.parent_ids == [a.node_id]
    assert a.child_ids == a_children_before + [child.node_id]
    assert a.parameters == {"lr": 0.1, "optimizer": "sgd"}


def test_tc_20_branch_with_chosen_subset(graph):
    a = by_title(graph, "A")
    only_optimizer = graph.branch(a.node_id, "only optimizer", ["optimizer"])
    nothing = graph.branch(a.node_id, "nothing", [])
    assert only_optimizer.parameters == {"optimizer": "sgd"}
    assert nothing.parameters == {}


def test_tc_21_branch_with_unknown_key(graph):
    a = by_title(graph, "A")
    count = len(graph.nodes())
    with pytest.raises(ValidationError):
        graph.branch(a.node_id, "bad", ["lr", "momentum"])
    with pytest.raises(NodeNotFoundError):  # UC-02 A4a
        graph.branch("exp_9999", "orphan")
    assert len(graph.nodes()) == count
    assert len(a.child_ids) == 2


def test_tc_22_branch_from_completed_parent(graph):
    a = by_title(graph, "A")
    a.start()
    a.record_metric("accuracy", 0.8)
    a.complete()
    child = graph.branch(a.node_id, "new lr")
    child.set_parameter("lr", 0.05)
    assert child.parameters["lr"] == 0.05
    with pytest.raises(EditNotAllowedError):
        a.set_parameter("lr", 0.05)
    assert a.parameters["lr"] == 0.1


def test_tc_23_link_creating_cycle_is_rejected(graph):
    a, d = by_title(graph, "A"), by_title(graph, "D")
    edges_before = graph.edges()
    with pytest.raises(CycleDetectedError) as info:
        graph.link(d.node_id, a.node_id)  # D would become a parent of its ancestor A
    assert info.value.path[0] == a.node_id and info.value.path[-1] == a.node_id
    assert d.node_id in info.value.path
    assert graph.edges() == edges_before
    assert a.parent_ids == []


def test_tc_24_self_link_is_rejected(graph):
    a = by_title(graph, "A")
    with pytest.raises(CycleDetectedError):
        graph.link(a.node_id, a.node_id)
    assert a.parent_ids == [] and a.node_id not in a.child_ids


def test_tc_25_valid_link_is_bidirectional_and_idempotent(graph):
    b, c = by_title(graph, "B"), by_title(graph, "C")
    graph.link(b.node_id, c.node_id)
    graph.link(b.node_id, c.node_id)
    assert graph.edges().count((b.node_id, c.node_id)) == 1
    assert b.node_id in c.parent_ids and c.node_id in b.child_ids
    edges = graph.edges()
    for parent_id, child_id in (("exp_9999", c.node_id), (b.node_id, "exp_9999")):  # UC-02 B1a
        with pytest.raises(NodeNotFoundError):
            graph.link(parent_id, child_id)
    assert graph.edges() == edges


def test_tc_26_unlink_removes_both_directions(graph):
    b, d = by_title(graph, "B"), by_title(graph, "D")
    graph.unlink(b.node_id, d.node_id)
    assert (b.node_id, d.node_id) not in graph.edges()
    assert b.node_id not in d.parent_ids and d.node_id not in b.child_ids
    with pytest.raises(ValidationError):
        graph.unlink(b.node_id, d.node_id)


def test_tc_27_remove_node_bubbles_children_up(graph):
    a, b, c, d = (by_title(graph, t) for t in "ABCD")
    d.start()
    d.record_metric("accuracy", 0.7)
    children = graph.remove_node(b.node_id)  # A → B → D becomes A → D
    assert children == [d.node_id]
    assert graph.has_node(d.node_id) and not graph.has_node(b.node_id)
    assert d.parent_ids == [c.node_id, a.node_id]
    assert d.node_id in a.child_ids and b.node_id not in a.child_ids
    assert d.parameters == {"lr": 0.005} and d.results == {"accuracy": 0.7}
    assert all(b.node_id not in pair for pair in graph.edges())
    graph.remove_node(a.node_id)  # removing a root: children keep their other parents or become roots
    assert d.parent_ids == [c.node_id] and c.parent_ids == []
    edges, count = graph.edges(), len(graph.nodes())
    with pytest.raises(NodeNotFoundError):  # UC-05 3b
        graph.remove_node("exp_9999")
    assert graph.edges() == edges and len(graph.nodes()) == count


def test_tc_28_constructor_rebuilds_children_and_drops_dangling_parents():
    a = ExperimentNode("exp_0001", "A")
    b = ExperimentNode("exp_0002", "B", parent_ids=["exp_0001", "exp_0404"])
    c = ExperimentNode("exp_0003", "C", parent_ids=["exp_0001", "exp_0002"])
    g = ExperimentGraph([c, b, a])
    assert sorted(a.child_ids) == ["exp_0002", "exp_0003"]
    assert b.child_ids == ["exp_0003"]
    assert b.parent_ids == ["exp_0001"]
    assert sorted(g.edges()) == [("exp_0001", "exp_0002"), ("exp_0001", "exp_0003"), ("exp_0002", "exp_0003")]
    assert g.ancestors("exp_0003") == {"exp_0001", "exp_0002"}
    assert g.descendants("exp_0001") == {"exp_0002", "exp_0003"}
    assert [n.node_id for n in g.roots()] == ["exp_0001"]


def test_tc_29_constructor_rejects_cyclic_files():
    a = ExperimentNode("exp_0001", "A", parent_ids=["exp_0003"])
    b = ExperimentNode("exp_0002", "B", parent_ids=["exp_0001"])
    c = ExperimentNode("exp_0003", "C", parent_ids=["exp_0002"])
    with pytest.raises(CycleDetectedError) as info:
        ExperimentGraph([a, b, c])
    assert set(info.value.path) == {"exp_0001", "exp_0002", "exp_0003"}


def test_tc_30_ids_are_unique_and_sequential(graph):
    assert [n.node_id for n in graph.nodes()] == ["exp_0001", "exp_0002", "exp_0003", "exp_0004"]
    assert graph.next_node_id() == "exp_0005"
    with pytest.raises(ValidationError):
        graph.add_node(ExperimentNode("exp_0001", "duplicate"))
    with pytest.raises(NodeNotFoundError):
        graph.get("exp_0404")


def chain_graph() -> ExperimentGraph:
    """R → A → B → C, plus R → X (A and B will be archived)."""
    g = ExperimentGraph()
    r = g.create_node("R")
    a = g.create_node("A", parent_ids=[r.node_id])
    b = g.create_node("B", parent_ids=[a.node_id])
    g.create_node("C", parent_ids=[b.node_id])
    g.create_node("X", parent_ids=[r.node_id])
    return g


def test_tc_31_archived_nodes_bubble_up_in_default_view():
    g = chain_graph()
    original = g.edges()
    g.get("exp_0002").archive()  # A
    assert ("exp_0001", "exp_0003") in g.visible_edges()  # B shows under R
    g.get("exp_0003").archive()  # B too: chain of archived nodes
    visible = g.visible_edges()
    assert sorted(visible) == [("exp_0001", "exp_0004"), ("exp_0001", "exp_0005")]
    assert g.edges() == original  # stored lineage untouched ("Show archived" view)
    assert g.get("exp_0004").parent_ids == ["exp_0003"]

    g.get("exp_0001").archive()  # archived root: its visible descendants become roots
    assert g.visible_edges() == []
    for node_id in ("exp_0001", "exp_0002", "exp_0003"):
        g.get(node_id).unarchive()
    assert sorted(g.visible_edges()) == sorted(original)


def test_tc_32_multi_parent_bubbling_is_deduplicated():
    g = ExperimentGraph()
    a = g.create_node("A")
    b = g.create_node("B", parent_ids=[a.node_id])
    c = g.create_node("C", parent_ids=[a.node_id])
    d = g.create_node("D", parent_ids=[b.node_id, c.node_id, a.node_id])
    b.archive()
    c.archive()
    assert g.visible_edges() == [(a.node_id, d.node_id)]
