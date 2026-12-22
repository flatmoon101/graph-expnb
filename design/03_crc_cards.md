03 - CRC Cards

Project B: Graph-Based Experimenters' Notebook

CRC stands for Class, Responsibility, Collaborator. Before drawing the class diagram, we split the notebook
into a few "workers". For each worker we wrote down:

Knows: the information it keeps.
Does: its jobs.
Works with: the other workers it needs.

Each worker is one of two kinds:

Information holder: keeps data and protects its own rules.
Service / controller: does a job for others or coordinates them, but keeps no experiment data of its own.

We found the workers by taking the nouns from the problem brief (project, experiment, parameter, metric,
template, lineage, search, notebook folder) and the verbs from the use cases (plan, branch, start, complete,
archive, search, save). Nouns with their own behaviour became workers. Nouns that are only a value, such as a
parameter or a metric, stayed as data inside a worker. Then we walked through every step of every use case and
asked "who knows enough to do this?".

To make the cards easier to follow, we compare every worker with something in a research lab.

There are 7 core workers, plus a few small helpers at the end.


Project (like one lab logbook for one research line)

Kind: information holder.
Used in: UC-04 Manage Projects, and indirectly in every other use case.
Knows: its id (also its folder name), its name, its description, whether it is archived, when it was created, and its experiment graph.
Does:
1. Renames itself and changes its description, and refuses an empty name.
2. Archives and unarchives itself.
3. Refuses an id that is not safe as a folder name.
4. Keeps exactly one graph, so experiments of different projects never mix (INV-16).
Works with: ExperimentGraph.


ExperimentGraph (like the wall chart that shows how all runs of one logbook connect)

Kind: information holder (it keeps the structure between experiments).
Used in: UC-01 Plan, UC-02 Branch & Link, UC-05 Archive or Delete, UC-06 Search.
Knows: every experiment of one project.
Does:
1. Finds an experiment by id, or reports that it does not exist.
2. Gives every new experiment the next free id (INV-10).
3. Creates a new experiment with zero, one or several parents.
4. Takes in a branch made by the parent and draws the arrow to it.
5. Adds and removes arrows, and refuses an arrow that would make a loop, naming the loop (G5).
6. Removes an experiment and moves its children up to its parents (INV-08).
7. Works out the arrows of the normal view, where archived experiments are skipped (INV-14).
8. Rebuilds the children of every experiment from the stored parents when a project is opened, and drops links to experiments that no longer exist.
Works with: ExperimentNode, GraphSearchEngine.


ExperimentNode (like one page for one run)

Kind: information holder.
Used in: every use case.
Knows: its id, title, status, creation and completion times, parameters, metrics, chosen template, result table, result note, notes, attachment names, archived flag, parents and children.
Does:
1. Changes its own status with Start, Complete, Abandon, Reopen and Back to planned, and refuses any other move (G4).
2. Refuses to complete without at least one metric (G1).
3. Refuses parameter changes while COMPLETED or ABANDONED (G2), and result changes outside IN_PROGRESS (G3).
4. Refuses Back to planned while results are recorded, and clears the template when it goes back (G6).
5. Checks its own data: a title, parameter and metric names that are not empty, metric values that are real numbers, and a status that fits its data.
6. Makes a branch child with the parameters the researcher picked. It is the natural maker, because it holds those parameters.
7. Gives out copies of its lists, never the lists themselves, so nobody can change it behind its back.
Works with: NodeStatus.


GraphSearchEngine (like the lab assistant who looks things up for you)

Kind: service.
Used in: UC-06 Search.
Knows: nothing of its own. It gets the experiments and the search every time.
Does:
1. Keeps the experiments that match every part of the search: status, metric and parameter comparisons, title words, archived or not.
2. After that, keeps only the best run(s) when the search has best, max or min, with ties included.
Works with: SearchQuery, ExperimentNode.


NodeStorageRepository (like the filing cabinet)

Kind: service (saving and loading).
Used in: every use case that saves something.
Knows: the notebook folder.
Does:
1. Turns an experiment into a Markdown file with a YAML header, and back again, using PyYAML only.
2. Saves safely through a temporary file, so a file is never left half written.
3. Opens a project: reads its project.yaml and all its experiment files and builds its graph.
4. Saves, lists and deletes projects.
5. Deletes experiment files and keeps copies of attached files under safe names.
6. Loads the shared result templates, and writes the built-in ones the first time.
7. Refuses a file that is broken or whose status does not fit its data, with the file name in the message.
Works with: Project, ExperimentGraph, ExperimentNode, ResultTemplate.


ResultTemplate (like a pre-printed results form)

Kind: information holder.
Used in: UC-03 Run & Record.
Knows: its name, its metric names and a short description, for example Classification: accuracy, precision, recall, F1.
Does:
1. Provides the built-in templates: Classification, Regression and Training run.
2. Tells which of its metrics are still missing from an experiment, so the screen can remind the researcher.
Works with: nobody.


NotebookService (like the lab manager who takes every request)

Kind: controller.
Used in: every use case. Every button on the screen goes through this worker.
Knows: the repository, the open projects and the templates.
Does:
1. Opens a notebook folder and loads all projects and templates, so the screen never deals with files.
2. Creates projects with a unique name and a folder-safe id, and renames, describes, archives and deletes them (INV-15). It is the only worker that sees all project names.
3. For every other request: finds the project and the experiment, lets them check their own rules, and then saves every file that changed, including children that were moved by a delete.
4. Turns parameter text typed on the screen into numbers, yes/no, lists or text. Metric text is passed on as typed, because the experiment checks metrics itself.
5. Runs a search inside the open project.
6. Passes every error back to the screen unchanged, so the researcher sees the exact reason.
Works with: Project, ExperimentGraph, ExperimentNode, NodeStorageRepository, SearchQuery, ResultTemplate.


Small helpers

SearchQuery (the search, written out): information holder. Reads the text of the search bar into a structured search and refuses mistakes, for example m.accuracy>> or two best terms. It also tells which metrics the search mentions, so the screen can show them on the boxes. Works with Condition, Ranking and NodeStatus.

Condition (one comparison, for example accuracy > 0.9): information holder. Decides whether a value matches. A missing value, or a number compared with text, never matches.

Ranking (one best, max or min term): information holder. Knows the metric and the direction, decides whether a metric is "lower is better" (loss, error, time, ...), and describes itself, for example "highest precision".

NodeStatus (the list of statuses): information holder. Knows the four statuses, PLANNED, IN_PROGRESS, COMPLETED and ABANDONED, and which moves between them are allowed.


Error messages

When something is not allowed, nothing changes and the researcher sees a clear message. Each kind of problem has its own name:

MissingResultsError: Complete without a metric (G1).
EditNotAllowedError: changing parameters or results in a status that does not allow it (G2, G3).
InvalidTransitionError: a status move that does not exist, or Back to planned while results are recorded (G4, G6).
CycleDetectedError: an arrow that would make a loop (G5).
ValidationError: wrong input, for example an empty title, a metric that is not a number, a mistake in the search, or a broken file.
NodeNotFoundError: the experiment does not exist.
ProjectNotFoundError: the project does not exist.

All of them belong to one family, NotebookError, so the screen can catch them in one place.


Why each job sits where it does

1. The guards sit in ExperimentNode, because it holds both the status and the data being guarded. If the screen or the service checked them, one could be forgotten.
2. The loop check and both "move the children up" rules sit in ExperimentGraph, because only the graph sees more than one experiment at a time.
3. The parent makes its own branch child, because it holds the parameters to copy. The graph then takes the child in and draws the arrow.
4. The service makes projects, because only the service sees every project name, which is needed to keep names unique.
5. Files stay behind the repository and search stays in the search engine. This keeps ExperimentNode small, and lets us test everything with a temporary folder and without starting the app.
6. There is one controller. The screen itself has no card: it only shows things and sends the researcher's clicks to NotebookService.
