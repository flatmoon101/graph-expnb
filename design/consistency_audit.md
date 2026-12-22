Consistency Audit (Phase 2, before m2-design-freeze)

Project B: Graph-Based Experimenters' Notebook


1. What was checked

Before freezing the design we checked that the seven design files and AGENTS.md tell the same story. Files
01 to 03 are frozen since the M1 commit, so every mismatch had to be fixed in 04 to 07 or in AGENTS.md.

The audit had three parts:

1. A scripted cross-check of the design files (section 2).
2. A manual read-through of every pair of files that the script cannot compare (section 3).
3. The read-only agent audit against @design/ and @AGENTS.md that the handout asks for (section 4). We have no
   OpenCode, so it ran in Claude Code plan mode, which is read-only in the same way as OpenCode PLAN mode.


2. Scripted cross-check

The script reads only the design files (no code exists yet). It checks:

1. Every call in 06_sequence_diagrams.puml to a domain object is a method (or the constructor) of that object's class in 04_class_diagram.puml.
2. Every guard in the state diagram legend (G1 to G6) appears in 01, 02 and 07.
3. Every use case in 02 has a sequence diagram and at least one TC row in 07.
4. Every transition in the state diagram's transition table is drawn as an arrow.
5. Every INV, PR and G id cited in 02 to 07 is defined in 01.
6. Every use case step code cited in 03, 06 and 07 (for example "UC-03 7e") exists in that use case in 02.
7. Every sequence diagram named in 07 exists in 06.
8. The TC rows are numbered TC-01 to TC-66 without gaps.

To make sure the script really catches problems, we first ran it on a copy of design/ with six planted
mistakes: a method that does not exist, a missing state arrow, an undefined INV id, two step codes that do not
exist, and an unknown sequence diagram. It reported all six. The first version missed the step code "2z"
because it only accepted the letters a to f. We widened the pattern and ran it again.

Result on the real design/: 23 classes, 6 guards, 6 use cases: OK, no findings.


3. Manual read-through

These points came up while writing and reviewing 04 to 07 against 01 to 03. Each row says how the design
handles it.

| Id | Files | Finding | How it was resolved |
|---|---|---|---|
| A-01 | 01, 05 | The lifecycle has no final status. Moving into IN_PROGRESS is allowed both by start() (from PLANNED) and by reopen() (from COMPLETED or ABANDONED), so the transition table alone cannot tell the two events apart: start() on a COMPLETED experiment would pass the table check. | The event source checks are drawn in the state diagram legend, and the private helper _require_source(event, *allowed) that enforces them is in the class diagram (AGENTS.md section 3). TC-05 lists every illegal event. |
| A-02 | 01 PR-02, 04 | The brief speaks of "creation time" and "completion time"; the class diagram uses created_at and executed_at. | Kept as a naming choice: executed_at is the handout's name. The class diagram note and TC-06 say that executed_at is the time of the last completion and is kept on reopen. |
| A-03 | 03, 04 | The class diagram has a base class StateGuardError (parent of MissingResultsError, EditNotAllowedError and InvalidTransitionError) that the CRC error list does not name. | Accepted. The CRC says all errors belong to one family, NotebookError; StateGuardError only groups the three state errors inside that family and adds no behaviour. |
| A-04 | 03, 04 | The CRC card of GraphSearchEngine works with SearchQuery and ExperimentNode; the class diagram also links it to Condition and Ranking. | Accepted. Condition and Ranking are parts of SearchQuery (03, "Small helpers"); the class diagram only makes the calls visible. |
| A-05 | 02 UC-03 7f, 04, AGENTS.md | The use case says buttons are never hidden, so the researcher always sees why something is not allowed. An agent could still be tempted to hide or disable buttons by status, which copies the lifecycle rules into the UI. | AGENTS.md section 4 says buttons stay visible and the domain guard decides. TC-65 checks that the UI holds no rules. |
| A-06 | 01 group decision 1, handout | The handout says that once COMPLETED, parameters are immutable and new parameters need branch_child(). Our lifecycle can reopen a COMPLETED experiment, and its parameters are editable again after that. | A deliberate decision of the group (01, group decision 1). Parameters stay locked while COMPLETED or ABANDONED (G2, TC-07, TC-48), and branching stays the way to try new parameters without touching the finished run (TC-22). To be discussed in the reflection report. |
| A-07 | 05, 06 SD-03 | In which order are G4 and G1 checked when complete() is called on a PLANNED experiment without metrics? | SD-03 checks the event source first (G4), then the metric (G1), so the researcher hears "invalid transition", not "record a metric". TC-05 covers it. |
| A-08 | 02 UC-01 1b, UC-04 1b, 2c, UC-05 2a | Some error flows happen only on the screen (no project open, delete cancelled, wrong project name typed). The domain tests cannot reach them. | Listed in 07 section 4 and covered by manual checks M-02 and M-06. |


4. Read-only agent audit (Claude Code plan mode, in place of OpenCode PLAN mode)

The agent read every file in design/ and AGENTS.md in plan mode and could not change any file. It ran the six
checks of the prompt in section 5. Files 01 to 03 were first confirmed to be the same as in the M1 commit. The
findings were fixed afterwards, outside plan mode, in 04 to 07 and AGENTS.md.

| Check | Result |
|---|---|
| 1. Messages in 06 exist in 04, names and parameters | 1 finding (F-04) |
| 2. State diagram matches 01 section 6 and UC-03 | no mismatch |
| 3. CRC responsibilities owned by the same class in 04 | 1 finding (F-02) |
| 4. Every use case and every error step covered by a TC row or a manual check | 1 finding (F-03) |
| 5. Every exception named in 01 to 07 exists in the errors package | no mismatch (9 names used, 9 declared) |
| 6. AGENTS.md does not contradict a design file | 1 finding (F-01) |

| Id | Finding | How it was resolved |
|---|---|---|
| F-01 | AGENTS.md section 4 said the UI calls only NotebookService methods, but SD-06 has the UI call SearchQuery.metric_names() and Ranking.describe() on objects the service returned. | AGENTS.md section 4 now says the UI changes or loads data only through NotebookService, and may read returned objects and call their read-only queries, never a mutator. |
| F-02 | The CRC says NodeStorageRepository refuses broken files and ExperimentGraph refuses duplicate ids and unknown links, both with ValidationError, but 04 had no "raises ValidationError" arrow from either class. | Both arrows added to 04. |
| F-03 | Three error steps pointed to tests that never make that call: UC-02 A4a (branch from a missing experiment) and B1a (link with a missing experiment) to TC-18 and TC-35, which only test create_node; UC-05 3b (delete a missing experiment) to TC-27 and TC-62, which do not delete an unknown id. | TC-21, TC-25 and TC-27 now also test the unknown id (NodeNotFoundError, nothing changed). 07 section 4 points A4a to TC-21, B1a to TC-25 and 3b to TC-27. The numbering TC-01 to TC-66 is unchanged. |
| F-04 | SD-00 drew "rebuild child_ids with link_child()" as a call from the graph to itself, although link_child() belongs to ExperimentNode. | SD-00 has an ExperimentNode participant and an explicit Graph -> Node : link_child(child_id) in a loop. |

After the fixes the scripted cross-check (section 2) was run again: OK, no findings.


5. Prompt used for the OpenCode audit

```
Read @AGENTS.md and every file in @design/. Do not change any file.
Check, and list every mismatch with file and line:
1. Every method or message used in 06_sequence_diagrams.puml exists with the same name and parameters in 04_class_diagram.puml.
2. Every transition and guard in 05_state_diagram.puml matches section 6 of 01_problem_brief.md and the flows of UC-03 in 02_use_cases.md.
3. Every responsibility in 03_crc_cards.md is owned by the same class in 04_class_diagram.puml.
4. Every use case and every "when something goes wrong" step in 02_use_cases.md is covered by a TC row or a manual check in 07_test_plan.md.
5. Every exception named in 01 to 07 exists in the errors package of 04_class_diagram.puml.
6. AGENTS.md does not contradict any design file.
Answer "no mismatch" for a check that passes.
```


6. Design refinements after m2-design-freeze

Every change to design/ after the tag gets its own "design: ..." commit and is listed here and in the
reflection report (AGENTS.md section 6).

| Id | Phase | Change | Why |
|---|---|---|---|
| D-01 | 3 | 04_class_diagram.puml: added the private helpers that raise a domain error. ExperimentNode: _clean_name, _to_metric, _as_text. Project: _clean_name, _as_text. SearchQuery: _parse_ranking, _parse_statuses, _parse_flag, _parse_condition. NodeStorageRepository: _safe_id, _safe_filename. _atomic_write now takes data: bytes instead of text: str. | AGENTS.md section 0 point 4 says a private helper that enforces a guard or rule must be in the diagram. When the domain code was planned, these input checks (INV-11, INV-12, PR-06, UC-06 2a) needed helpers the frozen diagram did not list. _atomic_write must also write attachments, which are bytes, so PR-05 (safe writes) holds for every file. scripts/uml_audit.py now flags any unmodeled private method that raises a domain error, so this cannot drift again. |

