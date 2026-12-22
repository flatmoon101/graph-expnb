"""TC-65: static check that src/ui contains no persistence or business logic (07_test_plan.md section 3.7)."""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

UI_DIR = Path(__file__).resolve().parent.parent / "src" / "ui"
ALLOWED_DOMAIN_NAMES = {"NotebookService", "NotebookError", "NodeStatus", "ExperimentNode", "ResultTemplate"}
FORBIDDEN_CALLS = {"open", "write_text", "read_text", "write_bytes", "read_bytes", "unlink", "rmtree"}
ENTITY_MUTATORS = {
    "start", "complete", "abandon", "reopen", "rename", "set_parameter", "remove_parameter", "record_metric",
    "remove_metric", "set_result_template", "set_result_table", "set_result_notes", "set_notes",
    "add_attachment", "remove_attachment", "archive", "unarchive", "branch_child", "link_parent",
    "unlink_parent", "link_child", "unlink_child",
}


def ui_files() -> list[Path]:
    files = sorted(UI_DIR.glob("*.py")) if UI_DIR.is_dir() else []
    if not any(f.name == "app.py" for f in files):
        pytest.skip("src/ui/app.py does not exist yet (Phase 4)")
    return files


def test_tc_65_ui_is_decoupled_from_persistence_and_rules():
    for path in ui_files():
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        assert "NodeStorageRepository" not in source, f"{path.name} references the repository"
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                assert all(alias.name.split(".")[0] != "yaml" for alias in node.names), f"{path.name} imports yaml"
            if isinstance(node, ast.ImportFrom):
                assert (node.module or "").split(".")[0] != "yaml", f"{path.name} imports yaml"
                if node.module and "domain" in node.module:
                    names = {alias.name for alias in node.names}
                    assert names <= ALLOWED_DOMAIN_NAMES, f"{path.name} imports {names - ALLOWED_DOMAIN_NAMES}"
            if isinstance(node, ast.Call):
                func = node.func
                name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
                # builtin open(...) is forbidden; dialog.open() / NotebookService.open() are not file I/O
                is_builtin_open = isinstance(func, ast.Name) and name == "open"
                assert is_builtin_open is False and (name not in FORBIDDEN_CALLS - {"open"}), (
                    f"{path.name}:{node.lineno} does file I/O via {name}()"
                )
                # entity mutators may only be reached through the service (``self._service.x``/``service.x``)
                if isinstance(func, ast.Attribute) and name in ENTITY_MUTATORS:
                    owner = ast.unparse(func.value)
                    assert owner.endswith("service"), f"{path.name}:{node.lineno} calls {owner}.{name}() directly"
            if isinstance(node, (ast.Assign, ast.AugAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for target in targets:
                    if isinstance(target, ast.Attribute) and target.attr.startswith("_") and not ast.unparse(
                        target.value
                    ).startswith("self"):
                        raise AssertionError(f"{path.name}:{node.lineno} writes private entity state")
