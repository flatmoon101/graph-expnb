"""Test-plan traceability audit (AGENTS.md §5: one test function per TC row).

Parses design/07_test_plan.md and tests/test_*.py and checks that:
  * every TC row has exactly one test function ``test_tc_<nn>_…``;
  * every ``test_tc_<nn>_…`` function has a TC row (no unplanned tests);
  * each test lives in the file named by its test-plan section heading, e.g. ``3.1 ... (tests/test_node.py)``.

Usage:  .venv/bin/python scripts/tc_audit.py            all rows (before m4-final-submission)
        .venv/bin/python scripts/tc_audit.py --domain   Phase 3: the UI rows (TC-65, TC-66) are listed as
                                                        deferred to Phase 4 instead of failing
Exit code 1 on any mismatch.
"""
from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAN = ROOT / "design" / "07_test_plan.md"
SECTION = re.compile(r"^3\.\d+\s.*\((tests/[\w/]+\.py)\)\s*$")
TOP_HEADING = re.compile(r"^\d+\.\s")
UI_TESTS = {"tests/test_ui_decoupling.py", "tests/test_graph_view.py"}
ROW = re.compile(r"^\|\s*TC-(\d+)\s*\|")
TEST = re.compile(r"^def (test_tc_(\d+)_\w+)\(", re.MULTILINE)


def planned_rows() -> dict[int, str]:
    """TC number -> test file named by the section the row belongs to."""
    rows: dict[int, str] = {}
    current = ""
    for line in PLAN.read_text(encoding="utf-8").splitlines():
        heading = SECTION.match(line)
        if heading:
            current = heading.group(1)
            continue
        row = ROW.match(line)
        if row and current:
            number = int(row.group(1))
            if number in rows:
                raise SystemExit(f"TC-{number:02d} appears twice in the test plan")
            rows[number] = current
        elif TOP_HEADING.match(line) and not line.startswith("3."):
            current = ""
    return rows


def test_functions() -> dict[int, list[tuple[str, str]]]:
    found: dict[int, list[tuple[str, str]]] = defaultdict(list)
    for path in sorted((ROOT / "tests").glob("test_*.py")):
        for name, number in TEST.findall(path.read_text(encoding="utf-8")):
            found[int(number)].append((f"tests/{path.name}", name))
    return found


def main() -> int:
    plan, tests = planned_rows(), test_functions()
    problems: list[str] = []
    domain_only = "--domain" in sys.argv[1:]
    for number, expected_file in sorted(plan.items()):
        if domain_only and expected_file in UI_TESTS and number not in tests:
            print(f"DEFERRED TC-{number:02d}: {expected_file} is written with the UI in Phase 4")
            continue
        hits = tests.get(number, [])
        if not hits:
            problems.append(f"TC-{number:02d}: no test function in {expected_file}")
        elif len(hits) > 1:
            problems.append(f"TC-{number:02d}: {len(hits)} test functions {[n for _, n in hits]}")
        elif hits[0][0] != expected_file:
            problems.append(f"TC-{number:02d}: {hits[0][1]} is in {hits[0][0]}, plan says {expected_file}")
    for number in sorted(set(tests) - set(plan)):
        problems.append(f"TC-{number:02d}: {tests[number][0][1]} has no row in 07_test_plan.md")
    expected = list(range(1, len(plan) + 1))
    if sorted(plan) != expected:
        problems.append(f"TC numbers are not consecutive: {sorted(set(expected) - set(plan))} missing")
    for line in problems:
        print("MISMATCH", line)
    print(f"checked {len(plan)} TC rows / {sum(len(v) for v in tests.values())} test functions: "
          f"{'OK' if not problems else f'{len(problems)} mismatch(es)'}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
