01 - Problem Brief

Project B: Graph-Based Experimenters' Notebook


1. The problem

A researcher almost never runs just one experiment. Training a model starts with a baseline. Then comes a
run with a smaller learning rate, then one with another optimizer, then one that merges the two best ideas.
After a few weeks there are dozens of runs, and each one grew out of an earlier one.

Most of us keep this history in a spreadsheet, a text file per run, or a paper notebook. That works for the
first few runs and then falls apart:

i. Nobody can see which run came from which (the lineage). A spreadsheet is a flat list.
ii. Runs that are only planned are not written down until they have finished, so ideas get lost.
iii. Results come in many shapes: a few numbers, a pasted table, a formula, a plot. They end up in different places.
iv. Finding things again is slow: "which runs reached more than 0.9 accuracy?", "what is still planned?",
    "which run had the best precision?" all mean scrolling through everything.
v. One person usually works on more than one research line at a time, and the runs of different lines get mixed.
vi. A run that failed and a run that is valid but not used in the final comparison look the same, so both are
    either deleted (and lost) or kept (and in the way).


2. What we want to build

A notebook where every experiment is one box in a graph. A box keeps the experiment's parameters, results and
notes, and arrows show which experiments it came from. An experiment can be written down while it is still
only planned, and filled in later. The boxes are coloured by status, so the state of a research line is clear
at a glance. A search bar finds experiments by status, result, parameter or title, highlights them in the
graph, and can point out the best run for a metric.

Everything is saved as plain text files (Markdown with a YAML header), one file per experiment, so the notebook
can be read and backed up without our app and without a database.


3. Who uses it

The researcher: plans, runs, records and searches experiments.

There is only one kind of user. A notebook folder belongs to one person, so there is no login, no roles and no
review by a supervisor.


4. Scope

In this version:
1. Plan an experiment with a title and parameters, as a new root or with one or more parents.
2. Branch a new experiment from an existing one and choose which parameters it keeps.
3. Move an experiment through its life (planned, in progress, completed, abandoned), forwards and backwards.
4. Record results: metrics (with ready-made result templates), a pasted result table and a result note.
5. Write an experiment note in Markdown, with LaTeX formulas.
6. Attach images and plots (nice to have).
7. Add or remove parent links later, without ever making a loop.
8. Archive or delete an experiment, without losing its children.
9. Search by status, metric, parameter and title; find the best run for a metric; highlight the matches.
10. Show the whole lineage as a graph coloured by status, with a side panel for the selected experiment.
11. Keep several projects (research lines) in one notebook.

Not in this version:
1. Comparing runs side by side, and exporting results to CSV, Excel or PDF. The files are already plain text.
2. Searching inside notes. Keywords only look at titles.
3. Accounts, roles, or several people editing at the same time.
4. Running the experiments themselves. The notebook only records them.
5. Links between experiments of different projects.
6. A home-made drawing canvas. The graph is drawn with Mermaid inside NiceGUI.


5. Words we use

Notebook: the folder on disk that holds all projects and the shared result templates.
Project: one research line, for example "Leaf disease classification". It has a name, a short description and its own experiments.
Experiment (node, box): one run, planned or done. It belongs to exactly one project.
Parameter: an input chosen before running, for example lr = 0.001 or optimizer = adam. A value can be a number, text, true/false or a list.
Metric: a number measured afterwards, for example accuracy = 0.93.
Result template: a ready-made list of metric names, for example Classification = accuracy, precision, recall, F1.
Result table: a text area where a whole table of results can be pasted.
Parent / child: the experiment a run came from / the runs that came from it.
Branch: a new planned child that copies the parameters the researcher picks.
Lineage: all parent-to-child arrows of a project. Arrows never loop back.
Abandoned: a status. The experiment was not run, or not finished.
Archived: a flag, not a status. The experiment is valid but left out of comparisons, so it is hidden from the normal view and from search.
Best: a search term that keeps only the run(s) with the best value of one metric.


6. The life of an experiment

An experiment is always in one of four statuses: PLANNED, IN_PROGRESS, COMPLETED and ABANDONED. These are the
only moves:

Start:            PLANNED -> IN_PROGRESS
Complete:         IN_PROGRESS -> COMPLETED, only with at least one metric (G1)
Back to planned:  IN_PROGRESS -> PLANNED, only when nothing is recorded (G6)
Reopen:           COMPLETED -> IN_PROGRESS, the results are kept so they can be corrected
Abandon:          PLANNED, IN_PROGRESS or COMPLETED -> ABANDONED, the results are kept
Reopen:           ABANDONED -> IN_PROGRESS, the results are kept
Back to planned:  ABANDONED -> PLANNED, only when nothing is recorded (G6)

There is no final status: every step can be undone. A completed experiment goes back to PLANNED in two steps:
Reopen, remove the results, then Back to planned. We did this on purpose, so results are never thrown away by a
single click.

The completion time is set every time an experiment is completed. It stays when the experiment is reopened or
abandoned later, so it always shows the last time the experiment was completed.

Archiving is separate from the status. An experiment can be archived and unarchived in any status, and its
status does not change.

The guards (checks that can refuse an action):

G1: Complete needs at least one metric. Otherwise the experiment stays IN_PROGRESS.
G2: Parameters cannot be changed while the experiment is COMPLETED or ABANDONED. Reopen it or branch from it.
G3: Metrics, the result table and the template can only be changed while the experiment is IN_PROGRESS.
G4: Any move that is not in the list above is refused, for example Complete on a PLANNED experiment.
G5: A parent link that would make a loop is refused. This is checked by the graph, not by one experiment.
G6: Back to planned only works while no metric and no result table are recorded.

When a guard refuses, nothing changes and the researcher sees a message with the reason.


7. Rules (invariants)

These must always be true, whatever the researcher does.

INV-01: The experiments of a project form a graph whose arrows never loop back (a DAG). Linking an experiment to itself or to one of its descendants is refused.
INV-02: A COMPLETED experiment always has at least one metric.
INV-03: While an experiment is COMPLETED, its parameters, metrics, result table and template cannot change.
INV-04: The status only changes along the moves in section 6.
INV-05: Parameters can be changed while PLANNED or IN_PROGRESS. Metrics, the result table and the template only while IN_PROGRESS.
INV-06: The title, the notes, the result note, the attachments and the archived flag can be changed in every status. They explain an experiment without changing what was run.
INV-07: Every parent link points to an experiment that exists in the same project, and the children of an experiment are always exactly the experiments that list it as a parent.
INV-08: Deleting an experiment never deletes its children. Each child loses that parent and gets the deleted experiment's parents instead, and keeps its own parameters and results.
INV-09: A branch is always PLANNED, has no results, and has exactly one parent: the experiment it was branched from.
INV-10: Experiment ids (exp_0001, exp_0002, ...) are unique inside a project and never change.
INV-11: Metric values are real numbers. Text such as "high" is refused.
INV-12: Every experiment has a title and every project has a name. Neither can be empty.
INV-13: A PLANNED experiment has no results: no metric and no result table.
INV-14: Archiving never changes the stored lineage. The normal view skips archived experiments and connects each visible experiment to its nearest visible ancestors. "Show archived" shows the real lineage.
INV-15: Project names are unique in a notebook, ignoring upper and lower case. A project's id is its folder name and never changes, even after a rename.
INV-16: Every experiment belongs to exactly one project, and links never cross projects.


8. How things are saved (persistence rules)

PR-01: Every experiment is one Markdown file: <notebook>/projects/<project id>/nodes/<experiment id>.md.
PR-02: The file starts with a YAML header between two --- lines: id, title, status, archived, created and completed times, parent ids, parameters, result template, metrics, result table, result note and attachment names. It is read and written with PyYAML (safe_load and safe_dump) only, never with regular expressions.
PR-03: The Markdown text below the header is the experiment note, LaTeX included.
PR-04: Only the parents are written in a file. The children are worked out from the parents when the project is opened, so every link is stored in exactly one place.
PR-05: Every accepted change is saved at once, and safely: the new content is written to a temporary file first and then replaces the old file, so a half-written file can never replace a good one. A refused action changes no file.
PR-06: Attachments are copied into <notebook>/projects/<project id>/attachments/<experiment id>/ under a safe file name and listed by name in the header.
PR-07: Result templates are kept in <notebook>/notebook.yaml and shared by all projects. The built-in templates are written there the first time, and the file may be edited by hand.
PR-08: Deleting an experiment removes its file and its attachment folder, and saves every child that was moved to a new parent. Deleting a project removes its whole folder.
PR-09: When a project is opened, a parent link to a file that no longer exists is dropped. A loop found in hand-edited files stops the loading with a clear message instead of showing a broken graph.
PR-10: A file whose status does not fit its data is refused with a clear message: COMPLETED without a metric, or PLANNED with results.
PR-11: Every project folder has a project.yaml with the project id, name, description, archived flag and creation time. The id must be the same as the folder name.


9. Group decisions

1. The whole lifecycle can go backwards, but parameters stay locked while an experiment is COMPLETED or ABANDONED. A finished result can be corrected after Reopen, but it cannot change by accident.
2. "Best" means the highest value, except for metrics that measure an error, a loss or a cost (loss, mae, mse, rmse, mape, error, runtime, latency, and names ending in loss, _error or _time). For those, best means the lowest. max: and min: let the researcher choose the direction.
3. "Best" looks at every status unless the search says otherwise. A promising run that is still in progress shows up too; "status:completed best:f1" ranks finished runs only.
4. Metrics are stored as typed (0.93, not 93%), and searches use the same scale (accuracy > 0.9).
5. Any experiment can be branched, also a COMPLETED one. Branching is the clean way to try new parameters while the finished run stays as it is.
6. Result templates are shared by all projects, so a researcher defines "Classification" once.
7. A project holds tens of experiments. Hiding archived experiments and highlighting search matches keep the graph readable at that size.


10. Size check (handout guardrails)

Core domain classes: 7 (see 03_crc_cards.md). The guardrail is 5 to 7.
State machine: one, the experiment lifecycle, with 4 statuses and 6 guards. The guardrail is at least 4 statuses and 3 guards.
Use cases: 6 (see 02_use_cases.md). The guardrail is 5 to 6.
Saving: Markdown with a YAML header, through PyYAML.


11. When are we done

1. Every use case in 02_use_cases.md, including what happens when something goes wrong, can be shown in the app.
2. After closing and opening the app again, every project and graph is exactly as it was.
3. The automated tests run offline, and switching off any guard makes at least one test fail.
4. The screen contains no business rules. Every button goes through one service class.
