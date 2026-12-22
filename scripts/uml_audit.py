"""UML-to-code fidelity audit (Phase 3 "manual UML-to-code audit", rubric category 2).

Parses design/04_class_diagram.puml and compares it with src/domain:
  * every class in package "src.domain" exists in the code;
  * every modeled method/attribute exists, with the same parameter names;
  * every public code method/property/class is modeled (finds unmodeled additions);
  * every private method that raises a domain error is modeled (AGENTS.md §0.4, refinement D-01);
  * src/domain has no private module-level functions (AGENTS.md §0.3: helpers live inside a modeled class).

Usage:  .venv/bin/python scripts/uml_audit.py      (exit code 1 on any mismatch)
"""
from __future__ import annotations

import dataclasses
import inspect
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import src.domain as domain  # noqa: E402
from src.domain import values  # noqa: E402

PUML = ROOT / "design" / "04_class_diagram.puml"


def parse_puml() -> dict[str, dict[str, list[str] | None]]:
    """class name -> {member name: [parameter names] for methods, None for attributes}."""
    classes: dict[str, dict[str, list[str] | None]] = {}
    current: str | None = None
    in_domain = False
    for raw in PUML.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line.startswith('package "src.domain"'):
            in_domain = True
        elif line.startswith('package "src.ui"'):
            in_domain = False
        if not in_domain:
            continue
        if line.startswith(("class ", "enum ")):
            name = line.split()[1]
            classes[name] = {}
            current = name if line.endswith("{") else None
            continue
        if current is None:
            continue
        if line == "}":
            current = None
            continue
        if not line or line[0] not in "+-#~" or set(line) <= {"-", "."} or line.startswith(".."):
            if current == "NodeStatus" and line.isupper():
                classes[current][line] = None
            continue
        body = line[1:].strip().replace("{static}", "").strip()
        if "(" in body:
            name = body.split("(", 1)[0].strip()
            args = body.split("(", 1)[1].rsplit(")", 1)[0]
            params = []
            depth = 0
            token = ""
            for ch in args + ",":
                if ch in "[(":
                    depth += 1
                elif ch in "])":
                    depth -= 1
                if ch == "," and depth == 0:
                    token = token.strip()
                    if token and token != "*":
                        params.append(token.split(":")[0].split("=")[0].strip().lstrip("*"))
                    token = ""
                else:
                    token += ch
            classes[current]["__init__" if name == current else name] = params
        else:
            classes[current][body.split(":")[0].strip()] = None
    return classes


def code_members(cls: type) -> dict[str, object]:
    members: dict[str, object] = {}
    for name, value in vars(cls).items():
        if name.startswith("__") and name != "__init__":
            continue
        members[name] = value
    if dataclasses.is_dataclass(cls):
        for field in dataclasses.fields(cls):
            members[field.name] = field
    return members


def main() -> int:
    problems: list[str] = []
    modeled = parse_puml()
    exceptions = {n for n in modeled if n.endswith("Error")}
    raises = re.compile(r"\braise\s+(?:" + "|".join(sorted(exceptions)) + r")\b")
    for class_name, members in modeled.items():
        target = values if class_name == "values" else getattr(domain, class_name, None)
        if target is None:
            problems.append(f"missing class {class_name}")
            continue
        if class_name in exceptions:
            for attr in members:
                if attr not in inspect.signature(target.__init__).parameters:
                    problems.append(f"{class_name}: attribute {attr} not set by constructor")
            continue
        actual = {n: getattr(target, n) for n in dir(target) if not n.startswith("__")} if class_name == "values" else code_members(target)
        for member, params in members.items():
            if params is None and member.startswith("_"):
                if f"self.{member}" not in inspect.getsource(target):
                    problems.append(f"{class_name}: private attribute {member} not used in code")
                continue
            if member not in actual and not hasattr(target, member):
                problems.append(f"{class_name}: modeled member {member} not in code")
                continue
            if params is not None:
                func = getattr(target, member)
                code_params = [p for p in inspect.signature(func).parameters if p not in ("self", "cls")]
                if code_params != params:
                    problems.append(f"{class_name}.{member}: UML {params} != code {code_params}")
        if class_name in ("values",):
            continue
        for name, value in actual.items():
            if name.startswith("_") and name != "__init__":
                continue
            if name == "__init__" and dataclasses.is_dataclass(target):
                continue
            if name not in members:
                problems.append(f"{class_name}: public member {name} is not modeled")
        for name, value in vars(target).items():
            func = getattr(value, "__func__", value)
            if not (name.startswith("_") and not name.startswith("__") and inspect.isfunction(func)):
                continue
            if not func.__module__.startswith("src.domain"):
                continue  # inherited machinery, e.g. Enum internals
            if name not in members and raises.search(inspect.getsource(func)):
                problems.append(f"{class_name}: private method {name} raises a domain error but is not modeled")
    for module_path in sorted((ROOT / "src" / "domain").glob("*.py")):
        for match in re.finditer(r"^def (_\w+)\(", module_path.read_text(encoding="utf-8"), re.MULTILINE):
            problems.append(f"{module_path.name}: private module-level function {match.group(1)} (move it into a class)")
    public_classes = {n for n in domain.__all__ if inspect.isclass(getattr(domain, n))}
    for name in sorted(public_classes - set(modeled)):
        problems.append(f"unmodeled domain class {name}")
    for line in problems:
        print("MISMATCH", line)
    total = sum(len(m) for m in modeled.values())
    print(f"checked {len(modeled)} classes / {total} members: {'OK' if not problems else f'{len(problems)} mismatch(es)'}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
