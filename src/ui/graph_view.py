"""graph_view «utility»: turns nodes and edges into Mermaid flowchart text (presentation only).

Design: 04_class_diagram.puml (package src.ui, graph_view.build_mermaid), SD-00, SD-06.
Colours: PLANNED grey, IN_PROGRESS amber, COMPLETED green, ABANDONED red (AGENTS.md section 4).
Search (UC-06 4, 4a, 4b): matching boxes get a thick purple border, non-matches fade, the searched metrics are
shown on every box, and a ranking result (``best:precision``) carries a ★ line.
"""
from __future__ import annotations

from src.domain import ExperimentNode, NodeStatus

STATUS_STYLE: dict[NodeStatus, tuple[str, str]] = {  # (fill, stroke)
    NodeStatus.PLANNED: ("#ECEFF1", "#78909C"),
    NodeStatus.IN_PROGRESS: ("#FFE0B2", "#FB8C00"),
    NodeStatus.COMPLETED: ("#C8E6C9", "#43A047"),
    NodeStatus.ABANDONED: ("#FFCDD2", "#E53935"),
}
MATCH_STROKE = "#8E24AA"
SELECTED_STROKE = "#1565C0"


def build_mermaid(
    nodes: list[ExperimentNode],
    edges: list[tuple[str, str]],
    selected_id: str | None,
    highlight_ids: set[str] | None,
    label_metrics: list[str] | None = None,
    match_note: str | None = None,
) -> str:
    """Mermaid ``flowchart TD`` text: status colours, dashed archived nodes, bold selection,
    highlighted matches with ``match_note`` (e.g. "★ highest precision"), faded non-matches."""
    lines = ["flowchart TD"]
    for node in nodes:
        matched = highlight_ids is not None and node.node_id in highlight_ids
        lines.append(f'    {node.node_id}["{_label(node, label_metrics, match_note if matched else None)}"]')
    for parent_id, child_id in edges:
        lines.append(f"    {parent_id} --> {child_id}")
    for node in nodes:
        fill, stroke = STATUS_STYLE[node.status]
        style = [f"fill:{fill}", f"stroke:{stroke}", "color:#212121", "stroke-width:2px"]
        if node.archived:
            style.append("stroke-dasharray:6 4")
        if highlight_ids is not None and node.node_id in highlight_ids:
            style[1] = f"stroke:{MATCH_STROKE}"
            style[3] = "stroke-width:5px"
        elif highlight_ids is not None:
            style.append("opacity:0.3")
        if node.node_id == selected_id:
            style[1] = f"stroke:{SELECTED_STROKE}"
            style[3] = "stroke-width:5px"
        lines.append(f"    style {node.node_id} {','.join(style)}")
    return "\n".join(lines)


def _label(node: ExperimentNode, label_metrics: list[str] | None = None, note: str | None = None) -> str:
    title = node.title if len(node.title) <= 30 else node.title[:29] + "…"
    parts = [f"<b>{_escape(node.node_id)}</b>", _escape(title)]
    metrics = node.results
    folded = {k.casefold(): (k, v) for k, v in metrics.items()}
    shown = [folded[m.casefold()] for m in (label_metrics or []) if m.casefold() in folded]
    if not shown and metrics:
        shown = [next(iter(metrics.items()))]
    for name, value in shown:
        parts.append(_escape(f"{name} = {value:g}"))
    if note:
        parts.append(f"<b>{_escape(note)}</b>")
    if node.archived:
        parts.append("<i>archived</i>")
    return "<br/>".join(parts)


def _escape(text: str) -> str:
    """Mermaid entity codes so titles cannot break the diagram syntax."""
    return (
        text.replace("#", "#35;")
        .replace('"', "#quot;")
        .replace("<", "#lt;")
        .replace(">", "#gt;")
        .replace("\n", " ")
    )
