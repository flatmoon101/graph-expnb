"""values «utility»: typed scalar parsing shared by parameter entry and the search language.

Design: 04_class_diagram.puml (values.parse_scalar), SD-01, SD-06.
"""
from __future__ import annotations

from datetime import date
from typing import Any

import yaml


def parse_scalar(text: str) -> Any:
    """UC-01 step 3 / UC-06: interpret raw text as a typed value using YAML scalar rules.

    ``"0.001"`` → 0.001, ``"32"`` → 32, ``"true"`` → True, ``"[1, 2]"`` → [1, 2], ``"adam"`` → "adam".
    Mappings, null-like words and dates stay plain text so a single field never turns into a
    nested structure or a surprising ``None``. Quote a value (``"'0.001'"``) to force a string.
    """
    stripped = text.strip()
    if not stripped:
        return ""
    try:
        value = yaml.safe_load(stripped)
    except yaml.YAMLError:
        return stripped
    if value is None or isinstance(value, (dict, date)):
        return stripped
    return value
