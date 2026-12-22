Architectural Reflection

Project B: Graph-Based Experimenters' Notebook


1. The architecture in short

The notebook has three layers. The NiceGUI screen (src/ui) only shows data and forwards clicks. NotebookService
is the single entry point to the domain: every use case is one service method, and the service saves every
experiment it changes right away (PR-05). The domain (src/domain) holds the rules:

* ExperimentNode guards its own lifecycle and fields (Information Expert). Every guard G1 to G6 is a check
  inside the node, so no caller can skip it.
* ExperimentGraph owns the nodes of one project and keeps the DAG valid: it refuses a link that would make a
  loop (G5) and rebuilds child_ids from the stored parent_ids, so the two can never disagree (INV-07).
* A node creates its own branches (Creator), so a child always starts PLANNED with inherited parameters.
* GraphSearchEngine evaluates a parsed SearchQuery; a small Ranking object decides whether a metric is better
  high or low (rule R2).
* NodeStorageRepository is the only class that touches files: one Markdown file per experiment with a YAML
  header, written atomically and read with yaml.safe_load.

The domain never imports the UI, and the UI never imports yaml or the repository. TC-65 checks this on every
test run.


2. How the phases went

| Phase | What we produced | Checkpoint |
|---|---|---|
| 1 | problem brief (16 invariants, 11 persistence rules), 6 use cases, CRC cards, written by hand | commit "M1: …" |
| 2 | class, state and sequence diagrams (SD-00 to SD-07), test plan (TC-01 to TC-66), AGENTS.md, audit | tag m2-design-freeze |
| 3 | domain code and tests against the frozen diagrams, plus uml_audit, tc_audit and mutation_check | tag m3-domain-verified |
| 4 | NiceGUI app, the two UI tests, demo data, this report | tag m4-final-submission |

Before this repository, we built a code-first prototype of the notebook in a separate repository with the help
of an AI coding agent (Claude Code), to learn what the researchers needed. This repository then followed the
phases: the Phase 1 documents were written by hand. In Phases 3 and 4 the prototype's code (domain, tests, UI and
demo data) was adapted to the frozen diagrams rather than written from scratch, and uml_audit, tc_audit and
mutation_check then checked it against the design.

The handout asks for an OpenCode PLAN mode audit. We had no OpenCode, so the same prompt ran in Claude Code plan
mode, which also cannot change files. The prompt and full results are in design/consistency_audit.md.


3. Discrepancies caught before the freeze

The plan-mode audit compared every pair of design files and found four mismatches that our own scripted check
had missed, because the script compares names, not meaning:

* F-01: AGENTS.md said "the UI calls only NotebookService methods", but SD-06 has the UI call
  SearchQuery.metric_names() and Ranking.describe() to label the boxes. A code agent following AGENTS.md would
  have broken SD-06, or the other way round. We narrowed the rule: the UI changes or loads data only through the
  service, and may call read-only queries on objects it gets back.
* F-02: the CRC cards say the repository and the graph refuse bad input with ValidationError, but the class
  diagram had no "raises" arrow from either class. Two arrows were added.
* F-03: three error steps (branch from, link to, and delete a missing experiment) pointed to test rows that
  never make that call. TC-21, TC-25 and TC-27 were widened, keeping the numbering.
* F-04: SD-00 drew child_ids being rebuilt as the graph calling itself, hiding that it calls
  ExperimentNode.link_child(). An explicit message and participant were added.

Our own read-through found the most important one (A-01). Our lifecycle has no final status, so IN_PROGRESS can
be reached from PLANNED by start() and from COMPLETED or ABANDONED by reopen(). A transition table alone would
let start() run on a COMPLETED experiment. We added event source checks to the state diagram and modeled the
helper _require_source(event, *allowed) that enforces them. We also fixed the order of the checks (A-07):
complete() on a PLANNED experiment reports "invalid transition" (G4) before "record a metric" (G1).


4. How the UML changed after the freeze

`git diff m2-design-freeze m3-domain-verified -- design/` shows exactly one refinement, D-01, made in its own
"design:" commit before any code was committed. In 04_class_diagram.puml:

```
 class ExperimentNode {
+  .. value checks (INV-11, INV-12) ..
+  - {static} _clean_name(value: Any, what: str) : str
+  - {static} _to_metric(value: Any) : float
+  - {static} _as_text(value: Any, what: str) : str
 class SearchQuery {
+  - {static} _parse_ranking(term: str) : Ranking
+  - {static} _parse_statuses(raw: str) : set[NodeStatus]
+  - {static} _parse_flag(raw: str) : bool
+  - {static} _parse_condition(body: str, term: str) : Condition
 class NodeStorageRepository {
-  - {static} _atomic_write(path: Path, text: str) : None
+  - {static} _atomic_write(path: Path, data: bytes) : None
```

Project, _safe_id and _safe_filename were changed in the same way (eleven helpers in total).

Why: AGENTS.md says a private helper that enforces a rule must be in the diagram. Our frozen diagram listed the
lifecycle guards but forgot the input checks behind INV-11 (finite metric values), INV-12 (non-empty names),
PR-06 (safe file names) and UC-06 2a (bad search terms). Leaving them out would have broken our own rule.
Inlining them into public methods would have hidden the same logic in a different place. The _atomic_write
change came from PR-05: attachments are bytes, and they need the same safe write as text files.

The lesson was that "helpers that enforce a guard" was too vague to check. We replaced it with a rule a script
can test: every private method that raises a domain error is modeled. scripts/uml_audit.py now enforces this
and also rejects private module-level functions. Phase 4 needed no design change:
`git diff m3-domain-verified m4-final-submission -- design/` is empty.


5. A deliberate difference from the handout

The handout says a COMPLETED experiment's parameters are immutable and new parameters need branch_child(). Our
users wanted to correct a wrong result without losing it, so no status is final: Reopen takes a COMPLETED or
ABANDONED experiment back to IN_PROGRESS (group decision 1, audit row A-06). The intent of the handout is kept:

* Parameters stay locked while COMPLETED or ABANDONED (G2, tested by TC-07, TC-48 and TC-57).
* Branching is still the way to try new parameters, and it leaves the finished run untouched (TC-22).
* A run with recorded results can never silently become PLANNED again (G6). The results must be removed first.


6. Verification

The pytest suite has 66 test functions, one per TC row, which run as 99 tests offline on tmp_path. Three
scripts tie the code to the design: uml_audit.py compares 21 classes and 186 members with the class diagram,
tc_audit.py checks one test per TC row in the right file, and mutation_check.py removes each of 14 guards and
rules in turn. Every mutant is caught by the tests that the test plan's guard table predicts.

Writing the mutation check taught us something about our own design. Because every event now has a source
check, the general transition-table check never fires on its own, so a wrong row in the table would not be
caught by any event test. TC-05 therefore also checks all 16 status pairs of the table directly.


7. What we would do differently

* Model input validation in the class diagram from the start, not only the lifecycle guards. That would have
  avoided D-01.
* Four error steps happen only on the screen: no open project (UC-01 1b, UC-04 1b), a wrong project name when
  deleting (UC-04 2c) and Cancel on delete (UC-05 2a). They are checked by hand (M-02, M-06), not by tests. A NiceGUI user-simulation test would automate
  them.
* The notebook is single-user. Atomic writes prevent half-written files, but two people editing the same
  experiment would overwrite each other. Shared notebooks would need a version field in the YAML header.
