"""Guard check (07_test_plan.md section 6): one mutant per rule in that table.

Disables each state/graph guard in a temporary copy of the project and runs pytest there.
Every mutant must be KILLED (at least one test fails). The working tree is never modified.

Usage:  .venv/bin/python scripts/mutation_check.py
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent

# name -> (file, original text, mutated text)
MUTATIONS = {
    "G1 complete() without a metric": (
        "src/domain/node.py",
        "            raise MissingResultsError(\n",
        "            pass  # MUTANT\n            MissingResultsError(\n",
    ),
    "G2 parameters editable in every status": (
        "src/domain/node.py",
        "        if self._status not in (NodeStatus.PLANNED, NodeStatus.IN_PROGRESS):\n",
        "        if False:  # MUTANT\n",
    ),
    "G3 results editable in every status": (
        "src/domain/node.py",
        "        if self._status is not NodeStatus.IN_PROGRESS:\n            hint",
        "        if False:  # MUTANT\n            hint",
    ),
    "G4 transition table": (
        "src/domain/status.py",
        "    NodeStatus.COMPLETED: frozenset({NodeStatus.IN_PROGRESS, NodeStatus.ABANDONED}),\n",
        "    NodeStatus.COMPLETED: frozenset(NodeStatus),  # MUTANT\n",
    ),
    "G4 event source check": (
        "src/domain/node.py",
        "        if self._status not in allowed:\n            raise InvalidTransitionError(self._status, None, event)\n",
        "",
    ),
    "G5 loop check in link()": (
        "src/domain/graph.py",
        "        if path is not None:\n            raise CycleDetectedError(path + [child_id])\n",
        "",
    ),
    "G6 back to planned with results": (
        "src/domain/node.py",
        "        if self._results or self._result_table:\n",
        "        if False:  # MUTANT\n",
    ),
    "INV-14 archived children shown higher": (
        "src/domain/graph.py",
        "                    if self._nodes[parent_id].archived:\n                        found.extend(visible_parents(parent_id))\n                    else:\n                        found.append(parent_id)\n",
        "                    found.append(parent_id)\n",
    ),
    "INV-08 delete moves children up": (
        "src/domain/graph.py",
        "                if parent_id not in child.parent_ids:\n                    child.link_parent(parent_id)\n                    self._nodes[parent_id].link_child(child_id)\n",
        "                pass\n",
    ),
    "UC-06 R2 lower is better": (
        "src/domain/search.py",
        '            kind = "min" if Ranking.lower_is_better(metric) else "max"\n',
        '            kind = "max"\n',
    ),
    "UC-06 R1 keep only the best value": (
        "src/domain/search.py",
        "        return [node for node, v in scored if v == target]\n",
        "        return [node for node, v in scored]\n",
    ),
    "PR-10 / INV-13 PLANNED with results": (
        "src/domain/node.py",
        "        if self._status is NodeStatus.PLANNED and (self._results or self._result_table):\n",
        "        if False:  # MUTANT\n",
    ),
    "INV-15 unique project names": (
        "src/domain/service.py",
        "        if any(p.name.casefold() == name.casefold() and p.project_id != exclude for p in self._projects.values()):\n",
        "        if False:  # MUTANT\n",
    ),
    "PR-09 loop check on load": (
        "src/domain/graph.py",
        "        self._assert_acyclic()\n",
        "\n",
    ),
}


def main() -> int:
    survivors = 0
    with tempfile.TemporaryDirectory() as tmp:
        for name, (rel, original, mutant) in MUTATIONS.items():
            work = Path(tmp) / "mutant"
            if work.exists():
                shutil.rmtree(work)
            shutil.copytree(
                PROJECT, work, ignore=shutil.ignore_patterns(".venv", ".git", "__pycache__", ".pytest_cache", "*_notebook")
            )
            target = work / rel
            source = target.read_text(encoding="utf-8")
            if source.count(original) != 1:
                print(f"{name:32s} -> ERROR: guard text not found in {rel}")
                survivors += 1
                continue
            target.write_text(source.replace(original, mutant), encoding="utf-8")
            run = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
                cwd=work, capture_output=True, text=True,
            )
            failed = sorted({line.split("::")[1].split("[")[0].split(" ")[0]
                             for line in run.stdout.splitlines() if line.startswith("FAILED")})
            killed = run.returncode != 0
            survivors += not killed
            print(f"{name:32s} -> {'KILLED  ' if killed else 'SURVIVED'} {', '.join(failed)}")
    print("all guards are covered by tests" if not survivors else f"{survivors} guard(s) not covered!")
    return 1 if survivors else 0


if __name__ == "__main__":
    sys.exit(main())
