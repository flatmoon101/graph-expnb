# Graph-Based Experimenters' Notebook

Final project for the **System Analysis** course (Final Capstone, Option B).

A notebook for researchers in which every experiment is a box in a graph. A box holds the experiment's
parameters, results and notes. Arrows show which earlier experiments it came from. Experiments can be written
down while they are only planned and filled in later. The graph is coloured by status. A search bar finds
experiments by status, metric, parameter or title, and can pick the best run for a metric.

![Class diagram](design/rendered/04_class_diagram.png)


## 1. The brief

Researchers run dozens of experiments that grow out of each other: a baseline, a run with a smaller learning
rate, a run with another optimizer, a run that combines the two best ideas. In a spreadsheet or a folder of
text files, this history is lost: nobody can see which run came from which, planned runs are never written
down, and finding "every run above 0.9 accuracy" means scrolling through everything.

The notebook solves this with:

* **A lineage graph.** Each experiment can have zero, one or several parents. The graph can never contain a
  loop.
* **A lifecycle.** PLANNED → IN_PROGRESS → COMPLETED, with ABANDONED available from any status. Nothing is
  final: a finished or abandoned run can be reopened to correct it, and a run with no results can go back to
  PLANNED.
* **Guards that protect the data.**
  * A run cannot be completed without at least one metric.
  * Parameters are locked while a run is COMPLETED or ABANDONED; branching tries new parameters without
    touching the finished run.
  * Results can only be edited while a run is in progress.
* **Several projects** in one notebook, each with its own graph.
* **Archive and delete.** Archived experiments are hidden, and deleting one never deletes its children. In
  both cases the children move up to the nearest remaining parent.
* **Human-readable storage.** One Markdown file with a YAML header per experiment, readable in any text editor.

The full requirements are in [design/01_problem_brief.md](design/01_problem_brief.md) and the six use cases are
in [design/02_use_cases.md](design/02_use_cases.md).


## 2. What we did

We followed the four phases of the capstone schedule. Each phase ends with a git checkpoint, so the history
shows that the design came before the code.

| Phase | Work | Checkpoint |
|---|---|---|
| 1 | Problem brief, use cases and CRC cards, written by hand | commit `M1: Problem brief, Use Cases, CRC` |
| 2 | Class, state and sequence diagrams, test plan, `AGENTS.md` rules for the coding agent, consistency audit | tag `m2-design-freeze` |
| 3 | Domain layer and test suite built to the frozen diagrams, plus three audit scripts | tag `m3-domain-verified` |
| 4 | NiceGUI app, demo data, demo script and architectural reflection | tag `m4-final-submission` |

Design files (`design/`, rendered pictures in `design/rendered/`):

| File | Content |
|---|---|
| `01_problem_brief.md` | problem, scope, invariants INV-01 to INV-16, persistence rules PR-01 to PR-11 |
| `02_use_cases.md` | UC-01 to UC-06 with every "when something goes wrong" flow, use case diagram |
| `03_crc_cards.md` | responsibilities and collaborators of each class |
| `04_class_diagram.puml` | exact class names, attributes and method signatures |
| `05_state_diagram.puml` | experiment lifecycle with guards G1 to G6 |
| `06_sequence_diagrams.puml` | SD-00 to SD-07, one per use case plus opening the notebook |
| `07_test_plan.md` | TC-01 to TC-66 and the manual demo checks M-01 to M-08 |
| `consistency_audit.md` | cross-diagram audit before the freeze and the one later refinement (D-01) |

Before this repository, we built a code-first prototype in a separate repository to learn the requirements.
Its code was adapted to the frozen design here. The details, the audit findings and how the UML changed are
in [docs/architectural_reflection.md](docs/architectural_reflection.md).


## 3. Project layout

```
design/      UML diagrams and specifications (the source of truth)
src/domain/  domain layer: entities, graph, search, storage, NotebookService (no UI code)
src/ui/      NiceGUI app (app.py) and the Mermaid graph builder (graph_view.py)
tests/       pytest suite, one test per TC row of the test plan
scripts/     seed_demo.py (demo data), uml_audit.py, tc_audit.py, mutation_check.py
docs/        demo script and architectural reflection
AGENTS.md    rules for AI coding agents working in this repository
```

The UI calls only `NotebookService`. It never reads or writes files and holds no business rules: every rule is
checked in `src/domain`, and any error is shown as a notification.


## 4. How to run

Requirements: Python 3.11 or newer. The packages are pinned in `requirements.txt` (NiceGUI, PyYAML, pytest,
latex2mathml).

### 4.1 Install

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

On Windows, use `.venv\Scripts\python` and `.venv\Scripts\pip` instead of `.venv/bin/...` in every command.

### 4.2 Create the demo data (seed)

```bash
.venv/bin/python scripts/seed_demo.py demo_notebook
```

This fills the folder `demo_notebook` with 5 projects and 42 experiments in every status: multi-parent
merges, archived experiments, result tables, LaTeX notes and chart attachments. It goes through
`NotebookService` only, so every rule applies to the demo data too.

The seed has no randomness. Every run produces the same projects, values and ids (`exp_0001` …), which is what
[docs/demo_script.md](docs/demo_script.md) relies on. The target folder must be empty. To start over:

```bash
rm -rf demo_notebook && .venv/bin/python scripts/seed_demo.py demo_notebook
```

### 4.3 Start the app

```bash
.venv/bin/python -m src.ui.app --notebook demo_notebook
```

Then open http://localhost:8080. Other options:

```bash
.venv/bin/python -m src.ui.app                                   # your own notebook in ./notebook_data
.venv/bin/python -m src.ui.app --notebook my_notebook --port 8081  # any folder, any port
```

A folder that does not exist yet is created when the first project is saved.

### 4.4 Search examples

Type these into the search bar:

| Search | Finds |
|---|---|
| `status:planned,in_progress` | experiments with one of these statuses |
| `m.accuracy>0.9` | a metric condition (operators `=`, `!=`, `<`, `<=`, `>`, `>=`) |
| `p.optimizer=adam p.lr<=0.001` | parameter conditions; terms are combined with AND |
| `cnn adam` | words in the title |
| `archived:yes` | also include archived experiments, which searches leave out by default |
| `best:precision` | the run(s) with the best precision (lowest for loss, error and time metrics) |
| `max:f1`, `min:val_loss` | the best run in an explicit direction |

### 4.5 Tests and checks

```bash
.venv/bin/python -m pytest -q                # 99 tests, offline
.venv/bin/python scripts/uml_audit.py        # code matches 04_class_diagram.puml
.venv/bin/python scripts/tc_audit.py         # one test per TC row of 07_test_plan.md
.venv/bin/python scripts/mutation_check.py   # switches off each guard; some test must fail every time
```


## 5. Where the data is stored

```
<notebook>/notebook.yaml                                  result templates, shared by all projects
<notebook>/projects/<project_id>/project.yaml             project name, description, archived flag
<notebook>/projects/<project_id>/nodes/exp_0001.md        one experiment: YAML header + Markdown notes
<notebook>/projects/<project_id>/attachments/exp_0001/    uploaded images and files
```

Every file can be opened and read in a text editor. Only the parent links are stored; the child links are
rebuilt when the notebook is loaded.

# Group 6:
| Name | Student ID |
|---|---|
| Kevin Giovani Tanoto | M11421806 |
| I Wayan Kintara Anggara Putra | M11401818 |
| Rubens Juristanto | M11502804 |
| Ahmad Rifqi Fadlurahman | M11402804 |
| Petrajoy Davidson | M11502803 |
