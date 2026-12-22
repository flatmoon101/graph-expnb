Live Stakeholder Demo Script (about 15 minutes)

Project B: Graph-Based Experimenters' Notebook

The demo walks through every use case (UC-01 to UC-06), every guard (G1 to G6) and the manual checks M-01 to
M-08 of 07_test_plan.md. Each step says what to click and what the audience should see. Every expected result
below was checked against the seeded notebook before the demo.


0. Setup (before the audience arrives)

```bash
.venv/bin/python -m pytest -q                                   # 99 passed
rm -rf demo_notebook && .venv/bin/python scripts/seed_demo.py demo_notebook
.venv/bin/python -m src.ui.app --notebook demo_notebook         # open http://localhost:8080
```

The seeded notebook has 5 projects (one archived) with 42 experiments:

| Project | Experiments | What it shows |
|---|---|---|
| Leaf disease classification (opens first) | exp_0001 to exp_0015 | every status; merges exp_0005 and exp_0013; archived exp_0008 and exp_0009 |
| Stock forecasting | exp_0001 to exp_0008 | Regression template; best:rmse |
| Sentiment analysis (product reviews) | exp_0001 to exp_0009 | result table and LaTeX notes |
| Customer churn prediction | exp_0001 to exp_0007 | custom metric roc_auc; chart attachment |
| Speech commands (paused) | exp_0001 to exp_0003 | an archived project |

The steps use the Leaf project unless they say otherwise. New experiments get the ids exp_0016 and exp_0017.


1. The notebook at a glance (1 min) — M-01

1. Colours: PLANNED grey, IN_PROGRESS amber, COMPLETED green, ABANDONED red.
2. exp_0005 "CNN–ViT ensemble" has two parents (exp_0002 and exp_0004): one experiment can combine two others.
3. exp_0010 hangs under exp_0002, although its stored parent is the archived exp_0009 (INV-14).
4. Switch Show archived on: exp_0008 and exp_0009 appear with a dashed border, and exp_0010 moves back under
   exp_0009. Switch it off again.


2. UC-06 Search Experiments (2 min) — M-08

| Type in the search bar | Expected |
|---|---|
| m.accuracy>0.9 | exp_0002, exp_0004, exp_0005, exp_0011, exp_0012 with a purple border, the others faded |
| status:completed m.accuracy>0.9 | exp_0002, exp_0004, exp_0011 |
| status:planned | exp_0006, exp_0010, exp_0013 |
| p.optimizer=adam p.lr<=0.001 | exp_0002, exp_0006, exp_0010, exp_0014, exp_0015 |
| best:precision | only exp_0012 (0.95, still IN_PROGRESS) with "★ highest precision"; every box shows its precision |
| status:completed best:accuracy | only exp_0011 (0.94) |
| best:inference_time | only exp_0015 with "★ lowest inference_time" (rule R2: time, loss and error are better when lower) |
| switch to Stock forecasting, best:rmse | only exp_0006 (LSTM + XGBoost stacking) |
| m.accuracy>> (error 2a) | red message under the bar; the previous results stay |

Clear the bar and switch back to Leaf.


3. UC-04 Manage Projects (1 min) — M-06

1. Open the project switcher: four active projects. Project → All projects… also lists the archived
   "Speech commands (paused)".
2. Project → New project…, name "leaf disease classification" → "a project named … already exists" (2a).
3. Create "Scratch" instead. Project → Delete project…, type "Scratc" → nothing is deleted (2c).
   Type "Scratch" → the project is gone and Leaf opens again.


4. UC-03 guards on a finished experiment (1 min)

Select exp_0004 "ViT-Small baseline" (COMPLETED).

1. Press Start → "invalid transition: cannot start() an experiment that is COMPLETED" (G4).
2. Press Back to Planned → "cannot replan() an experiment that is COMPLETED" (G4: a COMPLETED experiment reaches
   PLANNED only through Reopen).
3. Parameters tab: set lr to 0.01 → "parameters of a COMPLETED experiment are locked; reopen it, or branch from
   it to try new parameters" (G2).


5. UC-02 Branch (1 min)

1. Still on exp_0004, press Branch Experiment. Untick patch, title "ViT lr sweep", press Branch.
2. A grey exp_0016 appears under exp_0004 with model, lr and optimizer, but no patch.
3. Set its lr to 0.001: it saves, because the child is PLANNED.


6. UC-01 Plan Experiment (1 min)

1. New Experiment, press Create with an empty title → "title must not be empty"; the dialog stays open.
2. Title "Ensemble v2", parents exp_0003 and exp_0004, parameter weighting = 0.5 → exp_0017 with two arrows in.


7. UC-03 Run and Record Results (3 min)

On exp_0017 "Ensemble v2":

1. Results tab: add accuracy = 0.9 → "results can only be edited while in progress … press Start first" (G3).
2. Press Start (amber), then Complete → "record at least one metric before completing" (G1); it stays amber.
   Press Back to Planned → grey, because nothing is recorded yet (1d). Press Start again.
3. Pick the template Classification: accuracy, precision, recall and f1 are listed as missing. Enter
   accuracy = high → "metric value must be a number" (INV-11). Enter 0.96.
4. Press Back to Planned → "remove the recorded metrics and result table first" (G6); it stays amber.
5. Paste the result table below; it is shown as a table.
   ```
   | class | f1 |
   |---|---|
   | cat | 0.95 |
   ```
6. Notes tab: type `Loss $$L=-\sum y\log\hat y$$`; the preview shows the formula. Save notes.
7. Attachments tab: upload any PNG; a thumbnail appears.
8. Press Complete → green. Edit the notes again: notes stay editable in every status (INV-06).


8. UC-03 correcting a finished or abandoned experiment (2 min)

This is the group's own decision (01_problem_brief.md, group decision 1): no status is final.

1. exp_0004 (green) → Reopen → amber. Its results are kept and "executed" still shows the old time.
   Change accuracy to 0.935 and press Complete → green with a new executed time.
2. exp_0003 (green) → Abandon → red; its metrics are kept. Back to Planned → "remove the recorded metrics and
   result table first" (G6). Press Reopen, then Complete → green again.
3. exp_0007 (red) → Reopen → amber; the earlier train_loss = 2.3 is still there.


9. UC-02 Link and Unlink (1 min)

1. Select exp_0001, Lineage tab, add parent exp_0002 (its own child) →
   "cycle detected: exp_0001 → exp_0002 → exp_0001" (G5). Nothing changes.
2. Select exp_0006, add parent exp_0004 → a second arrow. Remove it again with the unlink icon.


10. UC-05 Archive or Delete (2 min) — M-07, M-06

1. Select exp_0003 → Archive. exp_0007 and exp_0017 now hang under exp_0001; exp_0017 keeps its arrow from
   exp_0004. Switch Show archived on: both move back under exp_0003. Unarchive exp_0003 and switch it off.
2. Select exp_0002 → Delete. The dialog says 3 child experiments will be re-attached to exp_0001. Press Cancel:
   nothing changes (2a).
3. Delete again and confirm. The message says "moved up to exp_0001: exp_0005, exp_0006, exp_0009".
   exp_0005 keeps its other parent exp_0004, and exp_0006 keeps its parameters (INV-08).


11. Persistence (1 min) — M-04, M-05

1. Stop the app (Ctrl+C) and start it again: every project and graph is the same.
2. Open demo_notebook/projects/leaf-disease-classification/nodes/exp_0017.md and the project.yaml next to the
   nodes folder in a text editor: a readable YAML header and the Markdown note with the formula.


12. Empty notebook (30 s) — M-02

```bash
.venv/bin/python -m src.ui.app --notebook empty_notebook --port 8081
```

The start page says "No open project" and offers New project (UC-01 1b, UC-04 1b). Stop it and delete the empty_notebook folder.


13. Instructor checks (2 min)

```bash
git tag                                                    # m2-design-freeze, m3-domain-verified, m4-final-submission
git diff m2-design-freeze m3-domain-verified -- design/    # only refinement D-01 (see the reflection, section 4)
git diff m3-domain-verified m4-final-submission -- design/ # empty
.venv/bin/python -m pytest -q                              # 99 passed
.venv/bin/python scripts/uml_audit.py                      # UML and code: OK
.venv/bin/python scripts/tc_audit.py                       # test plan and tests: OK
.venv/bin/python scripts/mutation_check.py                 # 14 guard mutants, all KILLED
```

Manual mutation check: in src/domain/node.py, comment out the whole G1 check in complete(), that is the four
lines from `if not self._results:` to the closing `)` of `raise MissingResultsError(`. Commenting out only the
raise would leave an empty if block, which is a syntax error. Run `.venv/bin/python -m pytest -q`: exactly
TC-04 and TC-57 fail (2 failed, 97 passed). Undo the change with `git checkout src/domain/node.py`.
