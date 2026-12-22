02 - Use Cases

Project B: Graph-Based Experimenters' Notebook

This file explains, step by step, what the researcher can do with the notebook. We wrote it before thinking
about code, so it has no class names. Rule ids such as INV-01 and guard ids such as G1 refer to
01_problem_brief.md.


1. Actors

Researcher: the only person who uses the notebook.

File storage: not a person. It is the notebook folder, where every experiment is one Markdown file and every
project has its own folder.


2. Use case diagram

```plantuml
@startuml 02_use_case_diagram
left to right direction
skinparam packageStyle rectangle

actor "Researcher" as R
actor "File storage\n(one file per experiment)" as FS <<system>>

rectangle "Graph-Based Experimenters' Notebook" {
  usecase "UC-01\nPlan Experiment" as UC01
  usecase "UC-02\nBranch & Link Lineage" as UC02
  usecase "UC-03\nRun & Record Results" as UC03
  usecase "UC-04\nManage Projects" as UC04
  usecase "UC-05\nArchive or Delete Experiment" as UC05
  usecase "UC-06\nSearch Experiments" as UC06
  usecase "View Experiment Graph" as VIEW
  usecase "Attach File" as ATT
  usecase "Show Archived Lineage" as SHOW
}

R --> UC01
R --> UC02
R --> UC03
R --> UC04
R --> UC05
R --> UC06

ATT ..> UC03 : <<extend>>
SHOW ..> UC05 : <<extend>>
UC01 ..> VIEW : <<include>>
UC02 ..> VIEW : <<include>>
UC06 ..> VIEW : <<include>>

UC01 --> FS
UC02 --> FS
UC03 --> FS
UC04 --> FS
UC05 --> FS
@enduml
```

How to read the diagram: the researcher can do six things (UC-01 to UC-06). Planning, branching and searching
always end with the updated graph on screen ("include"). Attaching a file and showing the archived lineage are
optional extras ("extend"). Every use case that changes something writes to the file storage. Search only
reads.

UC-01, UC-02, UC-03, UC-05 and UC-06 always work inside the project that is open. They never touch another
project's experiments (INV-16). Every accepted change is saved right away (PR-05), and a refused action changes
nothing.


3. The use cases

Every use case has the same parts: the goal, the normal steps, other options, and what happens when something
goes wrong. Other options and errors are numbered after the step they belong to (1a is about step 1).


UC-01: Plan Experiment

Goal: write down a new experiment before it runs, so the idea is not forgotten.

Steps
1. The researcher clicks New Experiment and types a title.
2. The researcher picks zero, one or several existing experiments as parents. Several parents means two ideas are combined.
3. The researcher adds parameters as name and value, for example lr = 0.001. Numbers become numbers, true/false becomes yes/no, everything else stays text.
4. The researcher clicks Create.
5. The system gives the experiment the next free id in the project (exp_0001, exp_0002, ...), sets it to PLANNED with no results, and links it to its parents.
6. The file is saved and a grey box appears in the graph.

Other options
2a. No parent is picked: the experiment becomes a new root in the graph.
3a. No parameters are entered: they can be added later, while the experiment is still PLANNED (UC-03).

When something goes wrong
1a. The title is empty: the dialog stays open with a message, and nothing is created.
1b. No project is open: the researcher is asked to create or open a project first (UC-04).
2b. A chosen parent no longer exists (for example it was deleted in another browser tab): "experiment not found", nothing is created.
3b. A parameter has no name: a message is shown and nothing is created.


UC-02: Branch & Link Lineage

Goal: try new parameter values based on an existing experiment (A: branch), and fix the lineage later by adding a parent (B: link) or removing one (C: unlink).

Steps A: Branch
A1. The researcher selects an experiment and clicks Branch Experiment.
A2. The system lists the experiment's parameters, all ticked. The researcher unticks the ones the new experiment should not keep, and types a title.
A3. The researcher clicks Branch.
A4. The system creates the child: PLANNED, only the ticked parameters, no results, and the selected experiment as its only parent (INV-09).
A5. The child is saved, drawn under its parent and selected, so its parameters can be changed straight away.

Steps B: Link a parent
B1. On the Lineage tab, the researcher picks another experiment of the same project under Add parent.
B2. The system checks that the new parent is not the experiment itself and not one of its descendants (G5).
B3. The link is added, the child's file is saved and the graph is redrawn.

Steps C: Unlink a parent
C1. The researcher clicks the unlink icon next to one of the parents.
C2. The link is removed and the child's file is saved. An experiment with no parents left becomes a root.

Other options
A2a. Every parameter is unticked: the child starts with no parameters.
A5a. The selected experiment is COMPLETED: branching works as usual. This is the clean way to try new parameters on a finished run, because the finished run itself stays locked.
B3a. The link already exists: nothing happens and no message is shown.

When something goes wrong
A2b. The child's title is empty: the dialog stays open with a message.
A2c. A ticked parameter no longer exists on the parent (the dialog was out of date): "unknown parameter", nothing is created.
A4a. The selected experiment no longer exists: "experiment not found".
B1a. One of the two experiments no longer exists: "experiment not found".
B2a. The new parent is the experiment itself: "cycle detected", nothing changes.
B2b. The new parent is a descendant, for example A under its grandchild C: "cycle detected: A -> B -> C -> A", nothing changes.
C2a. The link does not exist (the screen was out of date): a message is shown and nothing changes.


UC-03: Run & Record Results

Goal: take an experiment from planned to completed, forwards and backwards, and save its results, notes and attachments.

Steps
1. While the experiment is PLANNED, the researcher adjusts its parameters if needed and clicks Start. The box turns amber (IN_PROGRESS).
2. The researcher picks a result template, for example Classification. Fields for accuracy, precision, recall and F1 appear.
3. The researcher fills in the metrics. More metrics can be added by name.
4. The researcher pastes a result table and writes a short result note.
5. The researcher writes the experiment note in Markdown, with formulas such as $$L = -\sum y \log \hat y$$, and sees it rendered.
6. If they want, the researcher uploads images or plots (Attach File).
7. The researcher clicks Complete. The system checks that there is at least one metric (G1), sets the status to COMPLETED, records the completion time and locks the parameters and results. The box turns green.

Every step is saved at once.

Other options
1a. The researcher only edits parameters of a PLANNED experiment and does not start it yet: the change is saved, the status stays PLANNED.
1d. The experiment is IN_PROGRESS but nothing is recorded yet: Back to planned makes it PLANNED again and clears the chosen template.
3a. A mistyped metric can be removed while IN_PROGRESS.
5a. After completion, the title, notes, result note and attachments can still be changed (INV-06).
7a. The run failed or will not be done: Abandon works from PLANNED, IN_PROGRESS and COMPLETED. The box turns red. Recorded results are kept.
7b. A completed result needs a correction: Reopen makes it IN_PROGRESS with its results, so the metrics can be fixed and the experiment completed again.
7c. An abandoned experiment is tried again: Reopen makes it IN_PROGRESS with its results. If nothing was ever recorded, Back to planned also works.
7d. A completed experiment should go back to planning: Reopen, remove the results, then Back to planned.

When something goes wrong
1b. A parameter of a COMPLETED experiment is changed: "edit not allowed", with the hint to reopen it or branch from it (G2).
1c. A parameter of an ABANDONED experiment is changed: "edit not allowed", reopen it first (G2).
1e. Back to planned while a metric or a result table is recorded: "remove the recorded metrics and result table first" (G6). The status does not change.
2a. The chosen template is not in the notebook's template list (for example the file was edited by hand): a message, nothing changes.
3b. A metric value is not a number, for example "high": a message, the value is not saved (INV-11).
3c. A metric, the table or the template is changed while the experiment is still PLANNED: "results can only be edited while in progress", click Start first (G3).
3d. The same on a COMPLETED or ABANDONED experiment: "edit not allowed", reopen it first (G3).
6a. An attachment's file name contains a folder path or is empty: it is changed into a safe name, and a duplicate name gets a number added.
7e. Complete without any metric: "record at least one metric" (G1). The experiment stays IN_PROGRESS.
7f. A move that does not exist, for example Start on a COMPLETED experiment, Complete on a PLANNED one, Reopen on a PLANNED one, or Back to planned on a COMPLETED one: "invalid transition", the status does not change (G4). Buttons are not hidden, so the researcher always sees why something is not allowed.


UC-04: Manage Projects

Goal: keep separate research lines apart, for example "Leaf disease classification" and "Stock forecasting", each with its own experiments.

Steps
1. The researcher opens the Project menu and chooses New project. They type a name and, if they want, a short Markdown description.
2. The system checks the name, makes a folder-safe id from it ("Stock forecasting" becomes stock-forecasting, with -2 added if that id is taken), creates the empty project and saves its project.yaml.
3. The new project opens. From then on, the project switcher at the top changes which project the graph, search and side panel show.

Other options
1a. Rename / description: the name and description change. The id, the folder and the experiment ids stay the same.
1b. The notebook has no project yet: the start page offers New project, and All projects if there are archived ones.
1c. Archive project: the project disappears from the switcher and the next active project opens. Nothing is deleted.
1d. All projects, then Unarchive & open: an archived project becomes active again and opens.
1e. Delete project: the system says how many experiments will be removed and asks the researcher to type the project's name. If it matches, the whole project folder is removed.

When something goes wrong
2a. The name is empty, or another project already has it (upper and lower case do not count): a message, and the dialog stays open (INV-15).
2b. The project no longer exists (for example it was deleted in another browser tab): "project not found".
2c. The typed name does not match when deleting: nothing is deleted.


UC-05: Archive or Delete Experiment

Goal: clean up the graph. Archive keeps a valid experiment but leaves it out of comparisons; delete removes it for good. In both cases the children stay.

Steps: Archive
1. The researcher selects an experiment and clicks Archive.
2. The experiment is marked as archived and saved. It disappears from the normal view, and each child is drawn under the nearest ancestor that is not archived, also across several archived experiments in a row. The child of an archived root becomes a root. Search leaves the experiment out (INV-14).
3. With Show archived switched on (Show Archived Lineage), the real lineage comes back, and archived experiments have a dashed border.

Steps: Delete
1. The researcher selects an experiment and clicks Delete. The confirmation says to which parents the children will be moved.
2. The researcher confirms.
3. The experiment is removed. Each child loses it as a parent and gets its parents instead, without duplicates, and keeps its own parameters and results (INV-08).
4. The experiment's file and attachment folder are deleted, and every moved child is saved.
5. A message says which children were moved, and where to.

Other options
1a. Unarchive: the experiment and its own links appear again.
2a. The researcher cancels the delete: nothing happens.
3a. The experiment has no children: only the experiment itself is removed.
3c. The deleted experiment was a root: its children keep their other parents, or become roots.

When something goes wrong
3b. The experiment no longer exists: "experiment not found", and the screen is refreshed.


UC-06: Search Experiments

Goal: find experiments quickly, for example all runs with accuracy above 0.9, everything that is still planned, or the run with the best precision.

What can be typed (all terms must match):
status:planned or status:planned,in_progress: the status is one of these.
m.accuracy>0.9: compare a metric.
p.lr<=0.01 or p.optimizer=adam: compare a parameter. Two terms on the same name give a range, for example p.lr>=0.001 p.lr<=0.01.
archived:yes: include archived experiments.
best:precision: keep only the run(s) with the best value. max: and min: choose the direction.
Any other word: part of the title, upper and lower case do not count.
The comparison signs are =, !=, >, >=, < and <=.

How best, max and min work:
R1. They are applied last, after all other terms. Runs with the same best value are all kept. Runs without that metric drop out.
R2. Best means the highest value, except for error, loss and cost metrics, where it means the lowest (group decision 2 in the problem brief).
R3. They look at every status unless the search limits it, for example status:completed best:f1.

Steps
1. The researcher types in the search bar. The result is updated while typing.
2. The system turns the text into a structured search.
3. It checks every experiment of the open project, keeps the matches, and then applies best, max or min if there is one.
4. The matches are listed and get a thick coloured border in the graph. The other boxes fade.
   4a. Every box shows the metric(s) named in the search, so the values can be compared at a glance.
   4b. For best, max or min, the winning box is marked, for example "★ highest precision", and the summary line names it.
5. Clicking a match opens it in the side panel.

Other options
1a. The search bar is empty: nothing is highlighted, every visible experiment looks normal.
3a. An experiment does not have the metric or parameter: it does not match.
3b. A number is compared with text, for example p.optimizer>3: that experiment does not match.
3c. None of the matches has the metric used by best, max or min: an empty result with the hint "No matching experiment has that metric".

When something goes wrong
2a. The search has a mistake, for example m.accuracy>>, status:done, m.>0.5, best: without a metric, or two best/max/min terms: the message is shown under the search bar, and the previous result stays on screen.

Search never changes anything on disk.
