"""TC-66: graph_view.build_mermaid presentation of search results (07_test_plan.md section 3.8)."""
from __future__ import annotations

from src.domain import SearchQuery
from src.ui.graph_view import MATCH_STROKE, build_mermaid

from .test_search import ranked_graph


def test_tc_66_graph_highlights_matches_and_marks_the_best():
    g = ranked_graph()
    query = SearchQuery.parse("best:val_loss")
    best = {n.node_id for n in g.search(query)}
    text = build_mermaid(g.nodes(), g.edges(), None, best, query.metric_names(), f"★ {query.ranking.describe()}")
    lines = {line.split()[1]: line for line in text.splitlines() if line.strip().startswith("style")}
    assert f"stroke:{MATCH_STROKE}" in lines["exp_0004"] and "stroke-width:5px" in lines["exp_0004"]
    assert "opacity:0.3" in lines["exp_0001"] and MATCH_STROKE not in lines["exp_0001"]
    assert "★ lowest val_loss" in text and text.count("★") == 1
    assert "val_loss = 0.2" in text and "precision = 0.99" not in text  # the searched metric is shown
