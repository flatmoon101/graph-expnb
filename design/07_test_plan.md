07 - Test Plan

Project B: Graph-Based Experimenters' Notebook


1. How we test

Tool: pytest, offline, no network. Every test that touches files gets a fresh temporary notebook folder through pytest's tmp_path, so the real notebook is never used.
What is tested: everything in src/domain (experiments, statuses and guards, the graph, projects, search, saving and loading, the service). The screen is checked in two ways: a static check that it holds no business rules (TC-65), and a test of the text it sends to Mermaid (TC-66).
Naming: every TC row below has exactly one test function called test_tc_<nn>_<short_name>, in the file named in the section title. Parametrised tests count as one function.
Wrong inputs: every test of a refused action checks two things: the right error is raised, and nothing changed (the experiment, the graph or the file on disk).
Guard check: switching off any guard (G1 to G6) or any key rule must make at least one test fail (section 6).
Run: python -m pytest -q from the project folder.


2. Shared test data (tests/conftest.py)

node: a new PLANNED experiment "exp_0001", "Baseline", parameters lr = 0.01 and optimizer = adam.
running_node: the same experiment after start().
completed_node: the same experiment after start(), record_metric("accuracy", 0.91) and complete().
graph: a diamond A -> B, A -> C, B -> D, C -> D (D has two parents).
repo: a NodeStorageRepository on a temporary folder.
service: a NotebookService on a temporary folder with one empty project "Test" (id "test").


3. Test cases

P = the action should work, N = the action should be refused.


3.1 Experiment: statuses and guards (tests/test_node.py)

| TC | Use case / rule | What is checked | P/N | Expected |
|---|---|---|---|---|
| TC-01 | UC-01, INV-09 | A new experiment | P | PLANNED, no results, no completion time, creation time set |
| TC-02 | UC-03 step 1 | start() on a PLANNED experiment | P | IN_PROGRESS |
| TC-03 | UC-03 step 7, G1 | complete() with one metric | P | COMPLETED, completion time set |
| TC-04 | UC-03 7e, G1, INV-02 | complete() with no metric | N | MissingResultsError; still IN_PROGRESS; no completion time |
| TC-05 | UC-03 7f, G4, INV-04 | Every move that does not exist (parametrised): PLANNED complete / reopen / replan; IN_PROGRESS start / reopen; COMPLETED start / complete / replan; ABANDONED start / complete / abandon | N | InvalidTransitionError; status unchanged |
| TC-06 | UC-03 7a, 7b, 7c | abandon() from PLANNED, IN_PROGRESS and COMPLETED; reopen() from COMPLETED and from ABANDONED | P | statuses as in 05_state_diagram; metrics kept; after reopen() of a COMPLETED experiment the old completion time is kept, and completing again sets a new one |
| TC-07 | UC-03 1b, 1c, G2, INV-03 | set_parameter / remove_parameter on COMPLETED and on ABANDONED | N | EditNotAllowedError; parameters unchanged |
| TC-08 | UC-01 3b, UC-03 1a | Set, overwrite and remove parameters in PLANNED and IN_PROGRESS; empty parameter name | P/N | parameters updated; empty name -> ValidationError |
| TC-09 | UC-03 3c, 3d, G3, INV-05 | record_metric, remove_metric, set_result_table, set_result_template in PLANNED, COMPLETED and ABANDONED | N | EditNotAllowedError; results unchanged |
| TC-10 | UC-03 3b, INV-11 | Metric values: "0.93" accepted as 0.93; "high", True, nan and inf refused | P/N | number stored / ValidationError |
| TC-11 | UC-03 5a, INV-06 | Title, notes, result note, attachments and archived flag on a COMPLETED experiment | P | all can be changed |
| TC-12 | UC-01 1a, INV-12 | Empty or blank title when creating and when renaming | N | ValidationError; title unchanged |
| TC-13 | PR-10, INV-02, INV-13 | Data that does not fit the status: COMPLETED without a metric; PLANNED with a metric or a result table | N | ValidationError |
| TC-14 | INV-03, INV-07 | Changing the lists returned by parameters, results, attachments and parent_ids | N | the experiment itself does not change |
| TC-15 | UC-03 1d, 7c, G6 | replan() from IN_PROGRESS and from ABANDONED with nothing recorded | P | PLANNED; no template; parameters editable; start() works again |
| TC-16 | UC-03 1e, 7d, G6, INV-13 | replan() while a metric or a result table is recorded (parametrised, from IN_PROGRESS and ABANDONED); then again after removing it | N/P | InvalidTransitionError "remove the recorded ..."; status unchanged; after removal replan() works |


3.2 Graph (tests/test_graph.py)

| TC | Use case / rule | What is checked | P/N | Expected |
|---|---|---|---|---|
| TC-17 | UC-01 step 2, INV-07 | create_node with two parents | P | the new experiment has both parents; both list it as a child |
| TC-18 | UC-01 2b | create_node with a parent that does not exist | N | NodeNotFoundError; nothing added |
| TC-19 | UC-02 A, INV-09 | branch with all parameters | P | child PLANNED, all parent parameters, no results, one parent; parent unchanged except its children |
| TC-20 | UC-02 A2, A2a | branch with some parameters, and with none | P | exactly the chosen parameters; none -> empty |
| TC-21 | UC-02 A2c, A4a | branch with a parameter the parent does not have; branch from an id that does not exist | N | ValidationError / NodeNotFoundError; nothing added |
| TC-22 | UC-02 A5a | branch from a COMPLETED experiment | P | works; child parameters editable; parent still locked |
| TC-23 | UC-02 B2b, G5, INV-01 | link D as the parent of A in the diamond | N | CycleDetectedError naming the path; arrows unchanged |
| TC-24 | UC-02 B2a, G5 | link A to itself | N | CycleDetectedError |
| TC-25 | UC-02 B3, B3a, B1a | a valid link, then the same link again; a link with an unknown id | P/N | arrow added in both directions, only once / NodeNotFoundError, arrows unchanged |
| TC-26 | UC-02 C2, C2a | unlink an arrow; unlink an arrow that does not exist | P/N | arrow gone / ValidationError |
| TC-27 | UC-05 delete step 3, 3b, 3c, INV-08 | remove B from the diamond; remove a root; remove an unknown id | P/N | D gets A as parent (no duplicate), keeps its data; children of a root keep their other parents or become roots; no reference to the removed id is left / NodeNotFoundError, graph unchanged |
| TC-28 | PR-04, PR-09 | build a graph from experiments with parent ids only, one pointing to a missing experiment | P | children rebuilt; the missing parent id dropped |
| TC-29 | PR-09, INV-01 | build a graph whose parent ids form a loop (hand-edited files) | N | CycleDetectedError |
| TC-30 | INV-10 | next_node_id; add_node with an id that already exists | P/N | exp_0001, exp_0002, ...; duplicate -> ValidationError |
| TC-31 | UC-05 archive step 2, INV-14 | visible_edges with archived experiments: one archived, a chain of archived, an archived root; then unarchive | P | children drawn under the nearest visible ancestor; children of an archived root become roots; edges() unchanged; unarchive restores the normal view |
| TC-32 | UC-05, INV-14 | two archived parents leading to the same ancestor | P | exactly one visible arrow |


3.3 Projects (tests/test_project.py)

| TC | Use case / rule | What is checked | P/N | Expected |
|---|---|---|---|---|
| TC-33 | UC-04, INV-12, INV-15 | Project: name trimmed, rename, description, archive, unarchive; bad ids ("", upper case, "../x", "a/b", non-ASCII) and empty names | P/N | values updated / ValidationError, nothing changed |
| TC-34 | UC-04 steps 1-3, 1a, 1c, 1d, 1e, 2a, 2b, INV-15, PR-08, PR-11 | Through the service: id made from the name (-2 when taken), names unique ignoring case on create and rename, description, archive hides from list_projects(), everything survives a restart, delete removes the folder, unknown id | P/N | as described; unknown id -> ProjectNotFoundError |
| TC-35 | UC-04 step 3, INV-10, INV-16 | Two projects side by side | P/N | ids start at exp_0001 in each project; search only sees one project; a parent from another project -> NodeNotFoundError |


3.4 Search (tests/test_search.py)

| TC | Use case / rule | What is checked | P/N | Expected |
|---|---|---|---|---|
| TC-36 | UC-06 | status:planned and status:planned,in_progress | P | only those statuses |
| TC-37 | UC-06 | m.accuracy>0.9 | P | only experiments with accuracy above 0.9 |
| TC-38 | UC-06 | p.lr>=0.001 p.lr<=0.01 (range) and p.optimizer=adam | P | the right experiments |
| TC-39 | UC-06 | a plain word | P | matches titles, ignoring case; never matches notes |
| TC-40 | UC-05, UC-06 | archived experiments | P | left out by default; included with archived:yes |
| TC-41 | UC-06 2a | mistakes (parametrised): m.accuracy>>, m.>0.5, status:done, m.acc~3, p.lr>= | N | ValidationError |
| TC-42 | UC-06 3a, 3b | missing metric or parameter; p.optimizer>3; a Condition with an unknown operator | P/N | no match and no error / ValidationError |
| TC-43 | UC-06 R1, R3 | best:precision; together with status:completed; ties; upper case name; best:m.precision | P | only the top run(s); ties all kept |
| TC-44 | UC-06 R1, R2 | best:val_loss and best:rmse pick the lowest; max: and min: set the direction; best:runtime_s -> lowest; best:f1 -> highest | P | as described; runs without the metric left out |
| TC-45 | UC-06 3c, 4a, 2a | nobody has the metric; ranking after other filters; metric_names(); best: without a name; two ranking terms | P/N | empty result / the names / ValidationError |


3.5 Saving and loading (tests/test_repository.py)

| TC | Use case / rule | What is checked | P/N | Expected |
|---|---|---|---|---|
| TC-46 | PR-01, PR-02, PR-03 | save and load every field: multi-line table, LaTeX note, unicode, list parameter, times | P | the loaded experiment equals the saved one, field by field |
| TC-47 | PR-02, PR-04 | the file itself | P | starts with ---; header reads with yaml.safe_load and has every PR-02 field; the body is the note; children are not stored |
| TC-48 | PR-04, G2 | reload a graph with several parents and a COMPLETED experiment | P/N | same arrows and statuses; the reloaded COMPLETED experiment still refuses set_parameter (EditNotAllowedError) |
| TC-49 | PR-08 | delete_node | P | the .md file and the attachment folder are gone |
| TC-50 | UC-03 6a, PR-06 | attachments: "../x.png" saved as x.png, a duplicate name gets a number, delete works; ids with a folder separator refused | P/N | as described / ValidationError |
| TC-51 | PR-07 | templates | P | notebook.yaml created with the built-in templates; a hand-added template is loaded |
| TC-52 | PR-02, PR-10 | broken files (parametrised): no header, header not closed, bad YAML, header not a mapping, no title, unknown status, COMPLETED without a metric | N | ValidationError; load_graph names the file |
| TC-53 | PR-05 | saving leaves no temporary files | P | only *.md files in nodes/ |
| TC-54 | PR-11 | project.yaml | P/N | readable YAML with the description as a text block; a project_id that differs from the folder name -> ValidationError |


3.6 Service: whole use cases (tests/test_service.py)

| TC | Use case / rule | What is checked | P/N | Expected |
|---|---|---|---|---|
| TC-55 | UC-01, PR-05 | plan through the service with text values ("0.001"); restart the service on the same folder | P | lr == 0.001 (a number); the experiment is still there |
| TC-56 | UC-02 A, PR-04 | branch through the service | P | child file written; the parent's file is byte-for-byte unchanged |
| TC-57 | UC-03, G1, G2, G3 | the whole life: edit refused before start, complete refused without metric, then complete, reopen, correct the metric, complete again; restart | P/N | the right errors on the way; the file ends COMPLETED with the corrected metric |
| TC-58 | UC-02 B, C, G5 | a link that makes a loop; then a valid link and an unlink | P/N | CycleDetectedError and no file changed / parents updated after a restart |
| TC-59 | UC-05, INV-08, INV-14 | archive hides from list_experiments(), search("") and edges(); unarchive; delete | P | as described; delete removes the files and saves the moved children |
| TC-60 | UC-06 | search("status:completed m.accuracy>0.9") and search("status:planned") | P | the right ids |
| TC-61 | UC-03 2a | set_result_template with a name that is not a template | N | ValidationError; template unchanged |
| TC-62 | all use cases | every kind of NotebookError raised inside the domain | N | the service passes on the same error type |
| TC-63 | UC-03 1d, 1e, G6, PR-05 | Back to planned refused while a metric exists (file unchanged after restart), allowed after removing it | P/N | IN_PROGRESS, then PLANNED in the file |
| TC-64 | UC-05, INV-08, INV-14 | archive the middle of root -> mid -> leaf; then delete it | P | edges() shows root -> leaf, edges(include_archived=True) the stored lineage; after delete the leaf's file has parent_ids [root] |


3.7 Screen holds no rules (tests/test_ui_decoupling.py)

| TC | Use case / rule | What is checked | P/N | Expected |
|---|---|---|---|---|
| TC-65 | AGENTS.md section 4 | read the source of src/ui/*.py | P | no yaml import, no NodeStorageRepository, no file reading or writing, no assignment to experiment attributes, only allowed names imported from src.domain |


3.8 Graph picture (tests/test_graph_view.py)

| TC | Use case / rule | What is checked | P/N | Expected |
|---|---|---|---|---|
| TC-66 | UC-06 4, 4a, 4b | build_mermaid for best:val_loss | P | the winner has the thick highlight border and one "★ lowest val_loss" line; other boxes faded; every box shows val_loss |


4. Wrong inputs from 02_use_cases.md

| Situation in 02 | Covered by |
|---|---|
| UC-01 1a: title is empty | TC-12 |
| UC-01 1b: no project is open | Manual check M-02 |
| UC-01 2b: parent no longer exists | TC-18 |
| UC-01 3b: parameter has no name | TC-08 |
| UC-02 A2b: child title is empty | TC-12 |
| UC-02 A2c: unknown parameter | TC-21 |
| UC-02 A4a: branch from an experiment that no longer exists | TC-21 |
| UC-02 B1a: link with an experiment that no longer exists | TC-25 |
| UC-02 B2a, B2b: link would make a loop | TC-23, TC-24, TC-58 |
| UC-02 C2a: link does not exist | TC-26 |
| UC-03 1b, 1c: parameters of COMPLETED or ABANDONED | TC-07, TC-48, TC-57 |
| UC-03 1e: Back to planned with results | TC-16, TC-63 |
| UC-03 2a: unknown template | TC-61 |
| UC-03 3b: metric is not a number | TC-10 |
| UC-03 3c, 3d: results outside IN_PROGRESS | TC-09, TC-57 |
| UC-03 6a: unsafe attachment name | TC-50 |
| UC-03 7e: complete without a metric | TC-04, TC-57 |
| UC-03 7f: a move that does not exist | TC-05 |
| UC-04 2a: empty or used project name | TC-33, TC-34 |
| UC-04 2b: project no longer exists | TC-34 |
| UC-04 2c: typed name does not match on delete | Manual check M-06 |
| UC-05 2a: delete cancelled | Manual check M-06 |
| UC-05 3b: experiment no longer exists | TC-27 |
| UC-06 2a: mistake in the search | TC-41, TC-45 |
| UC-06 3a, 3b, 3c: no value, wrong type, nobody has the metric | TC-42, TC-45 |


5. Coverage per use case and rule

| Item | Sequence diagram | Tests |
|---|---|---|
| UC-01 Plan Experiment | SD-01 | TC-01, TC-08, TC-12, TC-17, TC-18, TC-55 |
| UC-02 Branch & Link Lineage | SD-02, SD-04 | TC-19 to TC-26, TC-56, TC-58 |
| UC-03 Run & Record Results | SD-03 | TC-02 to TC-16, TC-50, TC-57, TC-61, TC-63 |
| UC-04 Manage Projects | SD-07 | TC-33, TC-34, TC-35, TC-54 |
| UC-05 Archive or Delete Experiment | SD-05 | TC-27, TC-31, TC-32, TC-40, TC-49, TC-59, TC-64 |
| UC-06 Search Experiments | SD-06 | TC-36 to TC-45, TC-60, TC-66 |
| Opening a notebook | SD-00 | TC-28, TC-29, TC-48, TC-52, TC-54 |
| G1 complete needs a metric | SD-03 | TC-04, TC-57 |
| G2 parameters locked | SD-03 | TC-07, TC-48, TC-57 |
| G3 results only while IN_PROGRESS | SD-03 | TC-09, TC-57 |
| G4 only the drawn moves | SD-03 | TC-05 |
| G5 no loops | SD-04 | TC-23, TC-24, TC-29, TC-58 |
| G6 back to planned only without results | SD-03 | TC-15, TC-16, TC-63 |
| INV-13 / INV-14 / INV-15 / INV-16 | | TC-13, TC-16 / TC-31, TC-32, TC-64 / TC-33, TC-34 / TC-35 |
| PR-01 to PR-11 | SD-00 | TC-13, TC-28, TC-29, TC-46 to TC-55, TC-64 |


6. Guard check

Each rule below is switched off in a copy of the code (the check is commented out), and the tests are run.
At least the listed tests must fail. If all tests still pass, a test is missing.

| Rule switched off | Tests that must fail |
|---|---|
| G1 complete() without a metric | TC-04, TC-57 |
| G2 parameters editable in every status | TC-07, TC-48, TC-57 |
| G3 results editable in every status | TC-09, TC-57 |
| G4 transition table | TC-05 |
| G4 event source check (start, reopen, replan, abandon) | TC-05 |
| G5 loop check in link() | TC-23, TC-24, TC-58 |
| G6 back to planned with results | TC-16, TC-63 |
| INV-14 children of archived experiments shown under the nearest visible ancestor | TC-31, TC-32, TC-64 |
| INV-08 delete moves the children up | TC-27, TC-64 |
| UC-06 R2 lower is better for loss and error metrics | TC-44, TC-66 |
| UC-06 R1 keep only the best value | TC-43, TC-44 |
| PR-10 / INV-13 PLANNED with results refused on load | TC-13 |
| INV-15 unique project names | TC-34 |
| PR-09 loop check on load | TC-29 |


7. Manual checks (demo)

| Check | Steps | Expected |
|---|---|---|
| M-01 | Start the app on a notebook with demo data | grey, amber, green and red boxes; several projects in the switcher |
| M-02 | Open the app on an empty folder | start page asks for a new project (UC-01 1b, UC-04 1b) |
| M-03 | Walk through UC-01 to UC-06, including every "when something goes wrong" | a clear message each time; the app never crashes |
| M-04 | Close and start the app again | every project and graph is the same |
| M-05 | Open an experiment file and a project.yaml in a text editor | readable YAML header and Markdown text; a LaTeX note is shown as a formula in the app |
| M-06 | Press Delete, then Cancel; Delete project with a wrong name | nothing changes (UC-05 2a, UC-04 2c) |
| M-07 | Archive an experiment with children, then switch Show archived on and off | children move under the grandparent; the switch shows the real lineage |
| M-08 | Type best:precision | one box with a thick border and "★ highest precision" |
