"""NotebookApp: the NiceGUI interface of the Experimenters' Notebook (Interfacer).

Design: 04_class_diagram.puml (package src.ui), SD-00 … SD-07, AGENTS.md section 4.
The UI holds **no business rules**: every action calls one NotebookService method, and every
NotebookError is shown as a notification. Buttons are never pre-disabled, so the domain guards
(G1–G6) decide, and their messages are what the researcher sees.

UC-04: the header holds a project switcher; the open project is UI state and is passed to every
service call. UC-05 / INV-14: with "Show archived" off, children of archived experiments are drawn
under the nearest visible ancestor; with it on, the stored lineage is shown.

Run:  .venv/bin/python -m src.ui.app --notebook demo_notebook     → http://localhost:8080
"""
from __future__ import annotations

import argparse
from collections.abc import Callable
from pathlib import Path
from typing import Any

from nicegui import events, ui

from src.domain import ExperimentNode, NodeStatus, NotebookError, NotebookService
from src.ui.graph_view import STATUS_STYLE, build_mermaid

STATUS_COLOR = {
    NodeStatus.PLANNED: "blue-grey-6",
    NodeStatus.IN_PROGRESS: "orange-8",
    NodeStatus.COMPLETED: "green-7",
    NodeStatus.ABANDONED: "red-6",
}
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp")
MARKDOWN_EXTRAS = ["fenced-code-blocks", "tables", "latex"]
SEARCH_HELP = (
    "status:planned,in_progress · m.accuracy>0.9 · p.lr<=0.01 · p.optimizer=adam · archived:yes · title words · "
    "best:precision (highest; lowest for loss/error metrics such as rmse) · max:<metric> · min:<metric>"
)
_FAILED = object()


class NotebookApp:
    """Builds one browser page and forwards every user action to the NotebookService."""

    def __init__(self, service: NotebookService, project_id: str | None = None) -> None:
        self._service = service
        active = service.list_projects()
        self._project_id: str | None = project_id or (active[0].project_id if active else None)
        self._selected_id: str | None = None
        self._query_text = ""
        self._show_archived = False
        self._matches: list[ExperimentNode] | None = None
        self._search_metrics: list[str] = []
        self._search_note: str | None = None
        self._search_error = ""

    # ================================================================== page
    def build(self) -> None:
        """SD-00: header, DAG + search on the left, inspector on the right."""
        ui.add_css(".nicegui-markdown math[display=block]{display:block;margin:.5em 0}"
                   ".nicegui-markdown h1{font-size:1.5rem;line-height:1.3;margin:.3em 0}"
                   ".nicegui-markdown h2{font-size:1.25rem;margin:.3em 0}"
                   ".nicegui-markdown h3{font-size:1.1rem;margin:.3em 0}")
        with ui.header().classes("items-center bg-indigo-9 q-px-md"):
            ui.icon("account_tree", size="md")
            ui.label("Experiment Notebook").classes("text-h6")
            self._project_bar()
            ui.space()
            ui.switch("Show archived", on_change=self._on_toggle_archived).props("dark color=white").tooltip(
                "Off: archived experiments are hidden and their children attach to the nearest visible ancestor. "
                "On: the original lineage."
            )
            ui.button("New Experiment", icon="add", on_click=self._open_create_dialog).props("color=white text-color=indigo-9")
        self._workspace()

    @ui.refreshable_method
    def _workspace(self) -> None:
        """Graph + inspector of the current project, or a welcome card when there is none."""
        if self._project_id is None:
            with ui.column().classes("w-full items-center q-pa-xl"):
                ui.icon("science", size="xl").classes("text-indigo-9")
                ui.label("No open project").classes("text-h5")
                ui.label("A project groups the experiments of one research line, e.g. "
                         "“Leaf disease classification” or “Stock forecasting”.").classes("text-grey-8")
                with ui.row():
                    ui.button("New project", icon="create_new_folder", on_click=self._open_new_project_dialog)
                    if self._service.list_projects(include_archived=True):
                        ui.button("All projects", icon="folder_open", on_click=self._open_projects_dialog).props("outline")
            return
        with ui.splitter(value=55).classes("w-full").style("height: calc(100vh - 90px)") as splitter:
            with splitter.before:
                with ui.column().classes("w-full h-full q-pa-sm no-wrap"):
                    self._project_header()
                    ui.input(
                        "Search (UC-06)", placeholder="e.g. status:completed m.accuracy>0.9",
                        value=self._query_text, on_change=self._on_search,
                    ).props("clearable dense outlined").classes("w-full").tooltip(SEARCH_HELP)
                    self._search_feedback()
                    with ui.row().classes("gap-1"):
                        for status, (fill, stroke) in STATUS_STYLE.items():
                            ui.label(status.value).classes("text-caption q-px-sm rounded-borders").style(
                                f"background:{fill}; border:2px solid {stroke}"
                            )
                        ui.label("dashed = archived (shown only with 'Show archived') · click a node to inspect").classes("text-caption text-grey-7")
                    with ui.scroll_area().classes("w-full col"):
                        self._graph()
            with splitter.after:
                with ui.scroll_area().classes("w-full h-full"):
                    with ui.column().classes("w-full q-pa-sm"):
                        self._inspector()

    # ================================================================== UC-04 Manage Projects
    @ui.refreshable_method
    def _project_bar(self) -> None:
        """Project switcher + Project menu in the header."""
        projects = self._service.list_projects(include_archived=True)
        options = {
            p.project_id: p.name + (" (archived)" if p.archived else "")
            for p in projects
            if not p.archived or p.project_id == self._project_id
        }
        ui.select(options, value=self._project_id, on_change=lambda e: self._switch_project(e.value)).props(
            'dense dark standout="bg-indigo-8" options-dense'
        ).classes("w-64 q-ml-md").tooltip("Switch project")
        with ui.button(icon="folder", text="Project").props("flat color=white dense no-caps"):
            with ui.menu():
                ui.menu_item("New project…", on_click=self._open_new_project_dialog)
                if self._project_id is not None:
                    project = self._service.get_project(self._project_id)
                    ui.menu_item("Rename / description…", on_click=self._open_project_settings_dialog)
                    if project.archived:
                        ui.menu_item("Unarchive project", on_click=lambda: self._project_action(
                            self._service.unarchive_project, "Project unarchived"))
                    else:
                        ui.menu_item("Archive project", on_click=self._archive_current_project)
                    ui.menu_item("Delete project…", on_click=self._open_delete_project_dialog)
                ui.separator()
                ui.menu_item("All projects…", on_click=self._open_projects_dialog)

    def _project_header(self) -> None:
        project = self._service.get_project(self._project_id)
        count = len(self._service.list_experiments(project.project_id, include_archived=True))
        with ui.row().classes("w-full items-center no-wrap"):
            ui.label(project.name).classes("text-h6")
            if project.archived:
                ui.badge("ARCHIVED PROJECT", color="grey-7")
            ui.label(f"{count} experiment(s)").classes("text-caption text-grey-7")
        if project.description:
            with ui.expansion("Project description", icon="info", value=False).classes("w-full").props("dense"):
                ui.markdown(project.description, extras=MARKDOWN_EXTRAS).classes("w-full")

    def _switch_project(self, project_id: str | None) -> None:
        if not project_id or project_id == self._project_id:
            return
        self._project_id = project_id
        self._selected_id = None
        self._apply_search()
        self._reload_page()

    def _reload_page(self) -> None:
        self._project_bar.refresh()
        self._workspace.refresh()

    def _project_action(self, action: Callable[..., Any], done: str) -> None:
        try:
            action(self._project_id)
        except NotebookError as exc:
            ui.notify(f"{type(exc).__name__}: {exc}", type="negative", multi_line=True, close_button=True)
            return
        ui.notify(done, type="positive")
        self._reload_page()

    def _archive_current_project(self) -> None:
        name = self._service.get_project(self._project_id).name
        self._project_action(self._service.archive_project, f"Archived “{name}” (find it under All projects)")
        others = self._service.list_projects()
        if others:
            self._switch_project(others[0].project_id)

    def _open_new_project_dialog(self) -> None:
        with ui.dialog() as dialog, ui.card().classes("w-[32rem]"):
            ui.label("New project").classes("text-h6")
            name = ui.input("Name", placeholder="e.g. Stock forecasting").classes("w-full")
            description = ui.textarea("Description (Markdown, optional)").props("outlined autogrow").classes("w-full")

            def create() -> None:
                try:
                    project = self._service.create_project(name.value, description.value or "")
                except NotebookError as exc:
                    ui.notify(f"{type(exc).__name__}: {exc}", type="negative", multi_line=True, close_button=True)
                    return
                dialog.close()
                ui.notify(f"Project “{project.name}” created", type="positive")
                self._project_id = None
                self._switch_project(project.project_id)

            with ui.row().classes("w-full justify-end"):
                ui.button("Cancel", on_click=dialog.close).props("flat")
                ui.button("Create", icon="create_new_folder", on_click=create)
        dialog.open()

    def _open_project_settings_dialog(self) -> None:
        project = self._service.get_project(self._project_id)
        with ui.dialog() as dialog, ui.card().classes("w-[32rem]"):
            ui.label("Project settings").classes("text-h6")
            name = ui.input("Name", value=project.name).classes("w-full")
            description = ui.textarea("Description (Markdown)", value=project.description).props("outlined autogrow").classes("w-full")

            def save() -> None:
                try:
                    if name.value != project.name:
                        self._service.rename_project(project.project_id, name.value)
                    self._service.set_project_description(project.project_id, description.value or "")
                except NotebookError as exc:
                    ui.notify(f"{type(exc).__name__}: {exc}", type="negative", multi_line=True, close_button=True)
                    return
                dialog.close()
                ui.notify("Project saved", type="positive")
                self._reload_page()

            with ui.row().classes("w-full justify-end"):
                ui.button("Cancel", on_click=dialog.close).props("flat")
                ui.button("Save", icon="save", on_click=save)
        dialog.open()

    def _open_delete_project_dialog(self) -> None:
        project = self._service.get_project(self._project_id)
        count = len(self._service.list_experiments(project.project_id, include_archived=True))
        with ui.dialog() as dialog, ui.card():
            ui.label(f"Delete project “{project.name}”?").classes("text-h6")
            ui.label(f"All {count} experiment(s) and their attachments will be removed from disk.")
            ui.label("Tip: Archive project hides it but keeps every file.").classes("text-caption text-grey-7")
            confirm = ui.input("Type the project name to confirm").classes("w-full")

            def delete() -> None:
                if confirm.value != project.name:
                    ui.notify("The name does not match", type="warning")
                    return
                try:
                    self._service.delete_project(project.project_id)
                except NotebookError as exc:
                    ui.notify(f"{type(exc).__name__}: {exc}", type="negative", multi_line=True, close_button=True)
                    return
                dialog.close()
                ui.notify(f"Deleted project “{project.name}”", type="warning")
                others = self._service.list_projects()
                self._project_id, self._selected_id = (others[0].project_id if others else None), None
                self._apply_search()
                self._reload_page()

            with ui.row().classes("w-full justify-end"):
                ui.button("Cancel", on_click=dialog.close).props("flat")
                ui.button("Delete", icon="delete", on_click=delete).props("color=negative")
        dialog.open()

    def _open_projects_dialog(self) -> None:
        """All projects, including archived ones (the only place to reopen an archived project)."""
        with ui.dialog() as dialog, ui.card().classes("w-[36rem]"):
            ui.label("All projects").classes("text-h6")
            for project in self._service.list_projects(include_archived=True):
                count = len(self._service.list_experiments(project.project_id, include_archived=True))
                with ui.row().classes("w-full items-center no-wrap"):
                    ui.icon("inventory_2" if project.archived else "folder").classes("text-grey-7")
                    ui.label(project.name).classes("col text-weight-medium")
                    ui.label(f"{count} exp.").classes("text-caption text-grey-7")
                    if project.archived:
                        def unarchive(pid: str = project.project_id) -> None:
                            self._service.unarchive_project(pid)
                            dialog.close()
                            self._project_id = None
                            self._switch_project(pid)
                        ui.button("Unarchive & open", on_click=unarchive).props("dense outline")
                    else:
                        def open_project(pid: str = project.project_id) -> None:
                            dialog.close()
                            self._switch_project(pid)
                        ui.button("Open", on_click=open_project).props("dense")
            with ui.row().classes("w-full justify-end"):
                ui.button("Close", on_click=dialog.close).props("flat")
        dialog.open()

    # ================================================================== helpers
    def _run(self, action: Callable[..., Any], *args: Any, done: str | None = None) -> Any:
        """Call one service method; show domain errors as notifications; refresh on success."""
        try:
            result = action(*args)
        except NotebookError as exc:
            ui.notify(f"{type(exc).__name__}: {exc}", type="negative", multi_line=True, close_button=True)
            return _FAILED
        except OSError as exc:
            ui.notify(f"File error: {exc}", type="negative", close_button=True)
            return _FAILED
        if done:
            ui.notify(done, type="positive")
        self._refresh()
        return result

    def _refresh(self) -> None:
        self._apply_search()
        self._search_feedback.refresh()
        self._graph.refresh()
        self._inspector.refresh()

    def _select(self, node_id: str | None) -> None:
        self._selected_id = node_id
        self._graph.refresh()
        self._inspector.refresh()

    def _node_options(self, exclude: str | None = None) -> dict[str, str]:
        return {
            n.node_id: f"{n.node_id} — {n.title}"
            for n in self._service.list_experiments(self._project_id, include_archived=True)
            if n.node_id != exclude
        }

    # ================================================================== search + graph (UC-06, SD-06)
    def _on_search(self, e: events.ValueChangeEventArguments) -> None:
        self._query_text = e.value or ""
        self._apply_search()
        self._search_feedback.refresh()
        self._graph.refresh()

    def _apply_search(self) -> None:
        if not self._query_text.strip() or self._project_id is None:
            self._matches, self._search_error = None, ""
            self._search_metrics, self._search_note = [], None
            return
        try:
            query = self._service.parse_search(self._query_text)
            self._matches = self._service.search(self._project_id, self._query_text)
            self._search_metrics = query.metric_names()
            self._search_note = f"★ {query.ranking.describe()}" if query.ranking else None
            self._search_error = ""
        except NotebookError as exc:  # UC-06 2a: keep the previous results visible
            self._search_error = str(exc)

    def _on_toggle_archived(self, e: events.ValueChangeEventArguments) -> None:
        self._show_archived = bool(e.value)
        self._graph.refresh()

    @ui.refreshable_method
    def _search_feedback(self) -> None:
        if self._search_error:
            ui.label(self._search_error).classes("text-negative text-caption")
        if self._matches is None:
            return
        if self._search_note and self._matches:
            ui.label(f"{self._search_note[2:].capitalize()}: " + ", ".join(n.node_id for n in self._matches)).classes(
                "text-caption text-weight-bold"
            ).style("color:#8E24AA")
        elif self._search_note:
            ui.label("No matching experiment has that metric.").classes("text-caption text-grey-8")
        else:
            ui.label(f"{len(self._matches)} match(es) · highlighted in purple").classes("text-caption text-grey-8")
        with ui.row().classes("gap-1"):
            for node in self._matches:
                folded = {k.casefold(): (k, v) for k, v in node.results.items()}
                picked = [folded[m.casefold()] for m in self._search_metrics if m.casefold() in folded] or list(node.results.items())[:2]
                metrics = ", ".join(f"{k}={v:g}" for k, v in picked)
                ui.button(
                    f"{node.node_id} · {node.title}" + (f" · {metrics}" if metrics else ""),
                    on_click=lambda n=node.node_id: self._select(n),
                ).props(f"dense no-caps size=sm color={STATUS_COLOR[node.status]}")

    @ui.refreshable_method
    def _graph(self) -> None:
        nodes = self._service.list_experiments(self._project_id, include_archived=self._show_archived)
        if not nodes:
            ui.label("No experiments yet — click “New Experiment”.").classes("text-grey-7 q-pa-md")
            return
        highlight = {n.node_id for n in self._matches} if self._matches is not None else None
        text = build_mermaid(
            nodes, self._service.edges(self._project_id, self._show_archived), self._selected_id, highlight,
            self._search_metrics, self._search_note,
        )
        ui.mermaid(text, on_node_click=lambda e: self._select(e.node_id)).classes("w-full")

    # ================================================================== inspector
    @ui.refreshable_method
    def _inspector(self) -> None:
        if self._selected_id is None:
            ui.label("Select an experiment in the graph, or create a new one.").classes("text-grey-7 q-pa-md")
            return
        try:
            node = self._service.get_experiment(self._project_id, self._selected_id)
        except NotebookError:
            self._selected_id = None
            ui.label("The selected experiment no longer exists.").classes("text-grey-7 q-pa-md")
            return
        nid = node.node_id

        with ui.row().classes("w-full items-center no-wrap"):
            ui.badge(node.status.value, color=STATUS_COLOR[node.status]).classes("text-body2")
            if node.archived:
                ui.badge("ARCHIVED", color="grey-7").classes("text-body2")
            ui.label(nid).classes("text-caption text-grey-7")
        with ui.row().classes("w-full items-center no-wrap"):
            title = ui.input("Title", value=node.title).classes("col").props("dense")
            ui.button(icon="save", on_click=lambda: self._run(self._service.rename_experiment, self._project_id, nid, title.value)).props("flat dense").tooltip("Rename")
        created = node.created_at.strftime("%Y-%m-%d %H:%M")
        executed = node.executed_at.strftime("%Y-%m-%d %H:%M") if node.executed_at else "—"
        ui.label(f"created {created} · executed {executed}").classes("text-caption text-grey-7")

        with ui.row().classes("gap-1"):  # UC-03 lifecycle (guards G1, G4 are enforced by the domain)
            ui.button("Start", icon="play_arrow", on_click=lambda: self._run(self._service.start_experiment, self._project_id, nid, done="Started")).props("color=orange-8 dense")
            ui.button("Complete", icon="check", on_click=lambda: self._run(self._service.complete_experiment, self._project_id, nid, done="Completed")).props("color=green-7 dense")
            ui.button("Abandon", icon="block", on_click=lambda: self._run(self._service.abandon_experiment, self._project_id, nid)).props("color=red-6 dense")
            ui.button("Reopen", icon="replay", on_click=lambda: self._run(self._service.reopen_experiment, self._project_id, nid)).props("color=blue-grey-6 dense")
            ui.button("Back to Planned", icon="undo", on_click=lambda: self._run(self._service.replan_experiment, self._project_id, nid, done="Moved back to PLANNED")).props("color=blue-grey-4 dense")
        with ui.row().classes("gap-1"):
            ui.button("Branch Experiment", icon="call_split", on_click=lambda: self._open_branch_dialog(node)).props("color=indigo-7 dense")
            if node.archived:
                ui.button("Unarchive", icon="unarchive", on_click=lambda: self._run(self._service.unarchive_experiment, self._project_id, nid)).props("outline dense")
            else:
                ui.button("Archive", icon="archive", on_click=lambda: self._run(self._service.archive_experiment, self._project_id, nid, done="Archived: hidden, its children now show under its parent")).props("outline dense")
            ui.button("Delete", icon="delete", on_click=lambda: self._open_delete_dialog(node)).props("outline dense color=negative")

        with ui.tabs().classes("w-full") as tabs:
            t_params = ui.tab("Parameters")
            t_results = ui.tab("Results")
            t_notes = ui.tab("Notes")
            t_files = ui.tab("Attachments")
            t_lineage = ui.tab("Lineage")
        with ui.tab_panels(tabs, value=t_params).classes("w-full"):
            with ui.tab_panel(t_params):
                self._parameters_panel(node)
            with ui.tab_panel(t_results):
                self._results_panel(node)
            with ui.tab_panel(t_notes):
                self._notes_panel(node)
            with ui.tab_panel(t_files):
                self._attachments_panel(node)
            with ui.tab_panel(t_lineage):
                self._lineage_panel(node)

    def _parameters_panel(self, node: ExperimentNode) -> None:
        nid = node.node_id
        ui.label("Values are typed automatically: 0.01 → number, adam → text, true → boolean, [1, 2] → list.").classes("text-caption text-grey-7")
        for key, value in node.parameters.items():
            with ui.row().classes("w-full items-center no-wrap"):
                ui.label(key).classes("w-32 text-weight-medium")
                field = ui.input(value=str(value)).props("dense").classes("col")
                ui.button(icon="save", on_click=lambda k=key, f=field: self._run(self._service.set_parameter, self._project_id, nid, k, f.value)).props("flat dense")
                ui.button(icon="close", on_click=lambda k=key: self._run(self._service.remove_parameter, self._project_id, nid, k)).props("flat dense color=negative")
        with ui.row().classes("w-full items-center no-wrap"):
            new_key = ui.input("name").props("dense").classes("w-32")
            new_value = ui.input("value").props("dense").classes("col")
            ui.button("Set", icon="add", on_click=lambda: self._run(self._service.set_parameter, self._project_id, nid, new_key.value, new_value.value)).props("dense")

    def _results_panel(self, node: ExperimentNode) -> None:
        nid = node.node_id
        templates = {t.name: t for t in self._service.templates()}
        ui.select(
            {None: "— no template —", **{name: f"{name}: {', '.join(t.metric_names)}" for name, t in templates.items()}},
            label="Result template", value=node.result_template if node.result_template in templates else None,
            on_change=lambda e: self._run(self._service.set_result_template, self._project_id, nid, e.value),
        ).props("dense outlined").classes("w-full")
        template = templates.get(node.result_template or "")
        names = list(dict.fromkeys([*(template.metric_names if template else ()), *node.results]))
        if template and template.missing_metrics(node.results):
            ui.label("Missing: " + ", ".join(template.missing_metrics(node.results))).classes("text-caption text-orange-9")
        results = node.results
        for name in names:
            with ui.row().classes("w-full items-center no-wrap"):
                ui.label(name).classes("w-32 text-weight-medium")
                field = ui.input(value=f"{results[name]:g}" if name in results else "", placeholder="value").props("dense").classes("col")
                ui.button(icon="save", on_click=lambda n=name, f=field: self._run(self._service.record_metric, self._project_id, nid, n, f.value)).props("flat dense")
                if name in results:
                    ui.button(icon="close", on_click=lambda n=name: self._run(self._service.remove_metric, self._project_id, nid, n)).props("flat dense color=negative")
        with ui.row().classes("w-full items-center no-wrap"):
            metric_name = ui.input("custom metric").props("dense").classes("w-32")
            metric_value = ui.input("value").props("dense").classes("col")
            ui.button("Record", icon="add", on_click=lambda: self._run(self._service.record_metric, self._project_id, nid, metric_name.value, metric_value.value)).props("dense")

        ui.separator()
        table = ui.textarea("Result table (paste Markdown/text)", value=node.result_table).props("outlined autogrow").classes("w-full font-mono")
        ui.button("Save table", icon="save", on_click=lambda: self._run(self._service.set_result_table, self._project_id, nid, table.value, done="Table saved")).props("dense flat")
        if node.result_table:
            ui.markdown(node.result_table, extras=MARKDOWN_EXTRAS).classes("w-full")
        result_notes = ui.textarea("Result notes", value=node.result_notes).props("outlined autogrow").classes("w-full")
        ui.button("Save result notes", icon="save", on_click=lambda: self._run(self._service.set_result_notes, self._project_id, nid, result_notes.value, done="Result notes saved")).props("dense flat")

    def _notes_panel(self, node: ExperimentNode) -> None:
        nid = node.node_id
        ui.label("Markdown with LaTeX: inline $a^2+b^2$ or block $$\\sum_i x_i$$").classes("text-caption text-grey-7")
        with ui.row().classes("w-full no-wrap items-start"):
            editor = ui.textarea("Experiment notes", value=node.notes).props("outlined autogrow").classes("col font-mono")
            with ui.card().classes("col").props("flat bordered"):
                preview = ui.markdown(node.notes, extras=MARKDOWN_EXTRAS).classes("w-full")
        editor.on_value_change(lambda e: preview.set_content(e.value or ""))
        ui.button("Save notes", icon="save", on_click=lambda: self._run(self._service.set_notes, self._project_id, nid, editor.value, done="Notes saved")).props("dense")

    def _attachments_panel(self, node: ExperimentNode) -> None:
        nid = node.node_id

        async def upload(e: events.UploadEventArguments) -> None:
            data = await e.file.read()
            self._run(self._service.add_attachment, self._project_id, nid, e.file.name, data, done=f"Attached {e.file.name}")

        ui.upload(label="Attach images, graphs or files", multiple=True, auto_upload=True, on_upload=upload).classes("w-full")
        with ui.row().classes("w-full gap-2"):
            for name in node.attachments:
                with ui.card().classes("w-56"):
                    if name.lower().endswith(IMAGE_SUFFIXES):
                        ui.image(self._service.attachment_path(self._project_id, nid, name)).classes("w-full")
                    else:
                        ui.icon("description", size="lg")
                    with ui.row().classes("w-full items-center no-wrap"):
                        ui.label(name).classes("col text-caption ellipsis")
                        ui.button(icon="delete", on_click=lambda n=name: self._run(self._service.remove_attachment, self._project_id, nid, n)).props("flat dense color=negative")

    def _lineage_panel(self, node: ExperimentNode) -> None:
        nid = node.node_id
        ui.label("Parents (stored lineage)").classes("text-subtitle2")
        if not node.parent_ids:
            ui.label("none (root experiment)").classes("text-caption text-grey-7")
        for parent_id in node.parent_ids:
            with ui.row().classes("items-center gap-1"):
                ui.button(parent_id, on_click=lambda p=parent_id: self._select(p)).props("dense no-caps outline")
                ui.button(icon="link_off", on_click=lambda p=parent_id: self._run(self._service.unlink_parent, self._project_id, nid, p, done="Parent link removed")).props("flat dense color=negative").tooltip("Unlink parent (UC-02 C)")
        with ui.row().classes("w-full items-center no-wrap"):
            choice = ui.select(self._node_options(exclude=nid), label="Add parent", with_input=True).props("dense outlined").classes("col")
            ui.button("Link", icon="add_link", on_click=lambda: self._run(self._service.link_parent, self._project_id, nid, choice.value, done="Parent linked") if choice.value else None).props("dense")
        ui.label("Children").classes("text-subtitle2 q-mt-md")
        if not node.child_ids:
            ui.label("none").classes("text-caption text-grey-7")
        with ui.row().classes("gap-1"):
            for child_id in node.child_ids:
                ui.button(child_id, on_click=lambda c=child_id: self._select(c)).props("dense no-caps outline")

    # ================================================================== dialogs
    def _open_create_dialog(self) -> None:
        """UC-01 / SD-01."""
        if self._project_id is None:
            ui.notify("Create or open a project first", type="warning")
            return
        rows: list[tuple[ui.input, ui.input]] = []
        with ui.dialog() as dialog, ui.card().classes("w-[36rem]"):
            ui.label("New Experiment (UC-01)").classes("text-h6")
            title = ui.input("Title").classes("w-full")
            parents = ui.select(self._node_options(), label="Parents (optional; several = combine)", multiple=True, with_input=True).classes("w-full").props("use-chips")
            ui.label("Parameters").classes("text-subtitle2")
            container = ui.column().classes("w-full")

            def add_row() -> None:
                with container, ui.row().classes("w-full no-wrap"):
                    rows.append((ui.input("name").props("dense").classes("w-40"), ui.input("value").props("dense").classes("col")))

            add_row()
            ui.button("+ parameter", on_click=add_row).props("flat dense")

            def create() -> None:
                params = {k.value: v.value for k, v in rows if (k.value or "").strip() or (v.value or "").strip()}
                node = self._run(self._service.create_experiment, self._project_id, title.value, params, parents.value or [], done="Experiment planned")
                if node is not _FAILED:
                    dialog.close()
                    self._select(node.node_id)

            with ui.row().classes("w-full justify-end"):
                ui.button("Cancel", on_click=dialog.close).props("flat")
                ui.button("Create", icon="add", on_click=create)
        dialog.open()

    def _open_branch_dialog(self, node: ExperimentNode) -> None:
        """UC-02 / SD-02: the researcher chooses which parameters to inherit."""
        with ui.dialog() as dialog, ui.card().classes("w-[30rem]"):
            ui.label(f"Branch from {node.node_id} (UC-02)").classes("text-h6")
            title = ui.input("Child title", value=f"{node.title} (branch)").classes("w-full")
            ui.label("Inherit parameters").classes("text-subtitle2")
            boxes = {key: ui.checkbox(f"{key} = {value}", value=True) for key, value in node.parameters.items()}
            if not boxes:
                ui.label("The parent has no parameters.").classes("text-caption text-grey-7")

            def branch() -> None:
                keys = [key for key, box in boxes.items() if box.value]
                child = self._run(self._service.branch_experiment, self._project_id, node.node_id, title.value, keys, done="Branch created (PLANNED)")
                if child is not _FAILED:
                    dialog.close()
                    self._select(child.node_id)

            with ui.row().classes("w-full justify-end"):
                ui.button("Cancel", on_click=dialog.close).props("flat")
                ui.button("Branch", icon="call_split", on_click=branch)
        dialog.open()

    def _open_delete_dialog(self, node: ExperimentNode) -> None:
        """UC-05 delete steps 1-5, 2a / SD-05: confirm, then report where the children moved (INV-08)."""
        children = node.child_ids
        with ui.dialog() as dialog, ui.card():
            ui.label(f"Delete {node.node_id} “{node.title}”?").classes("text-h6")
            ui.label(
                f"{len(children)} child experiment(s) will be re-attached to "
                + (", ".join(node.parent_ids) if node.parent_ids else "nothing (they become roots)")
                + " and keep their own parameters and results."
                if children else "This experiment has no children."
            )
            ui.label("Tip: Archive keeps the record but hides it.").classes("text-caption text-grey-7")

            def delete() -> None:
                moved = self._run(self._service.delete_experiment, self._project_id, node.node_id)
                if moved is _FAILED:
                    return
                dialog.close()
                self._select(None)
                message = f"Deleted {node.node_id}"
                if moved:
                    target = ", ".join(node.parent_ids) if node.parent_ids else "root level"
                    message += f" · moved up to {target}: " + ", ".join(moved)
                ui.notify(message, type="warning", multi_line=True, close_button=True)

            with ui.row().classes("w-full justify-end"):
                ui.button("Cancel", on_click=dialog.close).props("flat")
                ui.button("Delete", icon="delete", on_click=delete).props("color=negative")
        dialog.open()


# ====================================================================== entry point
def main() -> None:
    parser = argparse.ArgumentParser(description="Graph-Based Experimenters' Notebook")
    parser.add_argument("--notebook", default="notebook_data", help="notebook folder (created if missing)")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    folder = Path(args.notebook).resolve()

    service: NotebookService | None = None
    startup_error = ""
    try:
        service = NotebookService.open(folder)
    except NotebookError as exc:  # SD-00: e.g. a hand-edited file created a cycle
        startup_error = f"{type(exc).__name__}: {exc}"

    def root() -> None:
        if service is None:
            with ui.column().classes("q-pa-xl"):
                ui.label("The notebook could not be opened").classes("text-h5 text-negative")
                ui.label(str(folder))
                ui.label(startup_error).classes("text-body1")
                ui.label("Fix the file named above in a text editor and restart the app.")
            return
        NotebookApp(service).build()

    ui.run(root, title=f"Experiment Notebook — {folder.name}", port=args.port, reload=False, show=False, favicon="🧪")


if __name__ in {"__main__", "__mp_main__"}:
    main()
