"""ResultTemplate: pre-built metric formats the researcher picks and fills in.

Design: 04_class_diagram.puml (ResultTemplate), 03_crc_cards.md (ResultTemplate), UC-03 step 2, PR-07.
The researcher picks a ready-made list of metric names and fills it in.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class ResultTemplate:
    """A named list of metric names (Information Holder)."""

    name: str
    metric_names: tuple[str, ...]
    description: str = ""

    @staticmethod
    def defaults() -> list[ResultTemplate]:
        """PR-07: built-in templates written to notebook.yaml on first use."""
        return [
            ResultTemplate(
                "Classification",
                ("accuracy", "precision", "recall", "f1"),
                "Prediction/classification metrics (values 0–1)",
            ),
            ResultTemplate(
                "Regression",
                ("mae", "mse", "rmse", "r2"),
                "Regression error metrics",
            ),
            ResultTemplate(
                "Training run",
                ("train_loss", "val_loss", "epochs", "runtime_s"),
                "Loss curves summary and cost of a training run",
            ),
        ]

    def missing_metrics(self, results: Mapping[str, float]) -> list[str]:
        """UC-03 step 3: metric names of this template that are not yet recorded."""
        return [name for name in self.metric_names if name not in results]
