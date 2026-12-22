# AGENTS.md — Contract for AI Coding Agents (OpenCode / Claude Code)

Project: **Graph-Based Experimenters' Notebook** (Final Capstone, Option B).
This file is binding for any AI agent that generates or edits code in this repository.

## 0. Source of Truth

1. The files in `design/` are the specification. Code follows the UML, never the other way round.
   * `01_problem_brief.md`: scope, lifecycle, guards G1–G6, invariants INV-01 … INV-16, persistence rules PR-01 … PR-11, group decisions
   * `02_use_cases.md`: UC-01 … UC-06 with step codes for other options and errors (e.g. UC-03 7e)
   * `03_crc_cards.md`: responsibilities and collaborators
   * `04_class_diagram.puml`: **exact class names, attributes and method signatures**
   * `05_state_diagram.puml`: lifecycle statuses, transitions, guards and event source checks
   * `06_sequence_diagrams.puml`: call order between objects (SD-00 … SD-07)
   * `07_test_plan.md`: TC-01 … TC-66, one test function each
2. `design/01` … `design/03` are frozen since the M1 commit. `design/04` … `design/07` are frozen at tag
   `m2-design-freeze`. Never edit them while generating code.
3. **Do not invent domain classes, public methods or exceptions** that are not in `04_class_diagram.puml`.
   If one is genuinely needed, stop and tell the user. The diagram is changed first, in a separate commit
   titled `design: <reason>`, and the change is listed in the reflection report.
4. Private helpers (`_name`) are allowed only inside a modeled class. A private helper that enforces a guard or
   rule must appear in the diagram.

## 1. Technology Lock

| Concern | Rule |
|---|---|
| Language | **Python 3.11+**. Type hints everywhere and `from __future__ import annotations`. |
| Persistence | **Markdown + YAML frontmatter**, one file per experiment, via **PyYAML** `yaml.safe_load` / `yaml.safe_dump` only. **No regex parsing of files**, no pickle, JSON or SQLite. |
| Tests | **pytest**. Offline with `tmp_path`. No network and no real notebook folder. |
| UI | **NiceGUI** (`ui.mermaid` for the DAG). No custom canvas or graph renderer. |
| Dependencies | Only `nicegui`, `pyyaml`, `pytest` and `latex2mathml` (listed in `requirements.txt`). Ask before adding any other. |

## 2. Repository Layout

```
design/            01–07 specification, consistency_audit.md, rendered/ (PNG + SVG of the diagrams)
src/domain/        status.py, errors.py, values.py, templates.py, node.py,
                   graph.py, project.py, search.py, repository.py, service.py
src/ui/            app.py (NotebookApp), graph_view.py (build_mermaid)
tests/             conftest.py, test_node.py, test_graph.py, test_project.py, test_search.py,
                   test_repository.py, test_service.py, test_ui_decoupling.py, test_graph_view.py
scripts/           seed_demo.py (demo data via NotebookService only),
                   uml_audit.py, tc_audit.py, mutation_check.py
docs/              demo script, architectural reflection
```

## 3. Domain Layer Rules (`src/domain/`)

* `src/domain` must **never** import `nicegui` or anything from `src/ui`.
* Every public method's docstring cites the use case(s), guard(s) and invariant(s) it implements, e.g.
  `"""UC-03 step 7 — G1/INV-02: complete only with at least one metric."""`
* Entities protect their own state. Collections are returned as **copies**, and every change goes through a guarded method.
* Guards raise the exact exception classes of the `errors` package in the class diagram:
  `MissingResultsError` (G1), `EditNotAllowedError` (G2, G3), `InvalidTransitionError` (G4, G6),
  `CycleDetectedError` (G5), `ValidationError`, `NodeNotFoundError`, `ProjectNotFoundError`.
  Never raise bare `Exception` / `ValueError` from the public API.
* The lifecycle has **no final status** (`05_state_diagram.puml`). `NodeStatus.can_transition_to()` holds the
  transition table; `ExperimentNode._require_source()` holds the event source checks. Both are needed, because
  IN_PROGRESS can be reached by `start()` and by `reopen()`.
* Only `parent_ids` is persisted. `child_ids` is rebuilt by `ExperimentGraph` (PR-04).
* Archiving never changes the stored lineage. `ExperimentGraph.visible_edges()` computes the normal view (INV-14).
* `NotebookService` saves every experiment it changes right after the change (PR-05), including children moved
  by a delete, and lets domain exceptions propagate unchanged.

## 4. UI Layer Rules (`src/ui/`)

* The UI changes or loads data **only** through `NotebookService` methods. It may read the properties of the
  objects the service returns and call their read-only queries (`SearchQuery.metric_names()`, `Ranking.describe()`),
  never a mutator. It must not:
  * import `yaml`, open, read or write files, or touch `NodeStorageRepository`;
  * assign to entity attributes or call entity mutators directly;
  * duplicate business rules (e.g. "is this transition legal?"). Buttons stay visible; the domain guard
    decides and the UI shows its message (UC-03 7f).
* Every service call that can fail is wrapped in `try / except NotebookError` and shows `ui.notify(str(e), type='negative')`.
* DAG: `ui.mermaid` flowchart, node colour by status (PLANNED grey, IN_PROGRESS amber, COMPLETED green,
  ABANDONED red), dashed border for archived, search matches with a thick border and the rest faded,
  the best match marked with ★.

## 5. Testing Rules

* One test function per TC row of `07_test_plan.md`, named `test_tc_<nn>_<short_name>`, in the file named by
  the test-plan section. No unplanned tests.
* Negative tests assert the exception **and** that the state or file did not change.
* `python -m pytest -q` must pass at 100% before tagging `m3-domain-verified` and `m4-final-submission`.
* Before `m3-domain-verified`: `scripts/uml_audit.py` (class diagram ↔ code), `scripts/tc_audit.py`
  (test plan ↔ tests) and `scripts/mutation_check.py` (07 section 6: every guard switched off makes a test fail)
  must all report no finding.

## 6. Git Discipline

| Phase | Checkpoint |
|---|---|
| M1 | `git commit -m "M1: Problem brief, Use Cases, CRC"` |
| M2 | `git tag m2-design-freeze` (after the cross-diagram audit; see `design/consistency_audit.md`) |
| M3 | `git tag m3-domain-verified` (domain + tests, all checks green) |
| M4 | `git tag m4-final-submission` (UI + demo + reflection) |

* After `m2-design-freeze`, any change to `design/` is a **deliberate refinement** in its own commit
  (`design: ...`) and must be listed in the reflection report.
* Agents never run git: no commit, tag, push, reset or history rewrite. The team runs every git command.

## 7. Commands

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest -q                               # tests
.venv/bin/python scripts/uml_audit.py                       # class diagram ↔ code
.venv/bin/python scripts/tc_audit.py                        # test plan ↔ tests
.venv/bin/python scripts/mutation_check.py                  # every guard has a failing test when removed
.venv/bin/python scripts/seed_demo.py demo_notebook         # demo data
.venv/bin/python -m src.ui.app --notebook demo_notebook     # run the UI (http://localhost:8080)
```
