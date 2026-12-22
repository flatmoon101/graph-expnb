"""Search: SearchQuery (specification), Condition (value object) and GraphSearchEngine.

Design: 04_class_diagram.puml, SD-06, UC-06. Typical searches are "all experiments with accuracy above
0.9" and "all experiments that are still PLANNED". Notes are not searched; keywords match titles only
(01_problem_brief.md §4).

Ranking (UC-06 R1-R3): ``best:precision`` keeps only the experiment(s) with the best value of that metric
among the ones matching the rest of the query. "Best" is the highest value, except for metrics that are
errors or costs (loss, mae, mse, rmse, mape, error, runtime …), where it is the lowest (group decision 2).
``max:<metric>`` and ``min:<metric>`` choose the direction explicitly. Ties are all returned.
"""
from __future__ import annotations

import shlex
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar

from .errors import ValidationError
from .status import NodeStatus
from .values import parse_scalar

if TYPE_CHECKING:
    from .node import ExperimentNode


@dataclass(frozen=True)
class Condition:
    """One comparison ``key operator value`` inside a SearchQuery."""

    key: str
    operator: str
    value: Any
    OPERATORS: ClassVar[tuple[str, ...]] = ("==", "!=", ">=", "<=", ">", "<")

    def __post_init__(self) -> None:
        """UC-06 2a: reject an empty key or an unknown operator."""
        if not isinstance(self.key, str) or not self.key.strip():
            raise ValidationError("search condition needs a key, e.g. m.accuracy>0.9")
        if self.operator not in self.OPERATORS:
            raise ValidationError(f"unknown operator {self.operator!r}; use one of {', '.join(self.OPERATORS)}")

    def evaluate(self, actual: Any) -> bool:
        """UC-06 step 3. A missing value or incomparable types never match (UC-06 3a/3b)."""
        if actual is None:
            return False
        if self.operator in ("==", "!="):
            equal = self._equals(actual, self.value)
            return equal if self.operator == "==" else not equal
        if not (self._is_number(actual) and self._is_number(self.value)):
            return False
        a, b = float(actual), float(self.value)
        return {">": a > b, ">=": a >= b, "<": a < b, "<=": a <= b}[self.operator]

    @staticmethod
    def _is_number(value: Any) -> bool:
        return isinstance(value, (int, float)) and not isinstance(value, bool)

    @classmethod
    def _equals(cls, actual: Any, expected: Any) -> bool:
        if cls._is_number(actual) and cls._is_number(expected):
            return float(actual) == float(expected)
        if isinstance(actual, str) and isinstance(expected, str):
            return actual.casefold() == expected.casefold()
        return actual == expected


_LOWER_IS_BETTER_NAMES = frozenset({"loss", "mae", "mse", "rmse", "mape", "smape", "error", "err", "wer", "cer",
                                    "perplexity", "runtime", "runtime_s", "latency", "time", "cost"})
_LOWER_IS_BETTER_SUFFIXES = ("loss", "_error", "_err", "_mae", "_mse", "_rmse", "_time", "_latency", "_runtime")


@dataclass(frozen=True)
class Ranking:
    """Value object: "keep the best experiment(s) by ``metric``" (``direction`` is ``max`` or ``min``)."""

    metric: str
    direction: str

    def __post_init__(self) -> None:
        """UC-06 2a: a ranking needs a metric name and a direction of max or min."""
        if not isinstance(self.metric, str) or not self.metric.strip():
            raise ValidationError("best: needs a metric name, e.g. best:precision")
        if self.direction not in ("max", "min"):
            raise ValidationError(f"ranking direction must be max or min, got {self.direction!r}")

    def describe(self) -> str:
        """UC-06 4b: wording for the UI badge, e.g. "highest precision"."""
        return f"{'highest' if self.direction == 'max' else 'lowest'} {self.metric}"

    @staticmethod
    def lower_is_better(metric: str) -> bool:
        """UC-06 rule R2: error and cost metrics (``val_loss``, ``rmse``, ``runtime_s`` …) are better when lower."""
        name = metric.casefold()
        return name in _LOWER_IS_BETTER_NAMES or name.endswith(_LOWER_IS_BETTER_SUFFIXES)


@dataclass(frozen=True)
class SearchQuery:
    """Structured search specification (all parts are combined with AND)."""

    statuses: frozenset[NodeStatus] = frozenset()
    metric_conditions: tuple[Condition, ...] = ()
    parameter_conditions: tuple[Condition, ...] = ()
    keywords: tuple[str, ...] = ()
    include_archived: bool = False
    ranking: Ranking | None = None

    def metric_names(self) -> list[str]:
        """UC-06 4a: metrics the query refers to (ranking first), shown on the matching boxes."""
        names = ([self.ranking.metric] if self.ranking else []) + [c.key for c in self.metric_conditions]
        return list(dict.fromkeys(names))

    @staticmethod
    def parse(text: str) -> SearchQuery:
        """UC-06 step 2: parse the search-bar language into a query (ValidationError on bad terms).

        ``status:planned,in_progress``  ``m.accuracy>0.9``  ``p.optimizer=adam``  ``archived:yes``  ``word``
        ``best:precision``  ``max:accuracy``  ``min:val_loss``   (at most one ranking term)
        """
        try:
            terms = shlex.split(text or "")
        except ValueError as exc:
            raise ValidationError(f"unbalanced quotes in search: {exc}") from exc

        statuses: set[NodeStatus] = set()
        metric_conditions: list[Condition] = []
        parameter_conditions: list[Condition] = []
        keywords: list[str] = []
        include_archived = False
        ranking: Ranking | None = None

        for term in terms:
            lower = term.lower()
            if lower.startswith(("best:", "max:", "min:")):
                if ranking is not None:
                    raise ValidationError("use only one best:/max:/min: term per search")
                ranking = SearchQuery._parse_ranking(term)
            elif lower.startswith("status:"):
                statuses.update(SearchQuery._parse_statuses(term[len("status:"):]))
            elif lower.startswith("archived:"):
                include_archived = SearchQuery._parse_flag(lower[len("archived:"):])
            elif lower.startswith(("m.", "metric.")):
                metric_conditions.append(SearchQuery._parse_condition(term[term.index(".") + 1:], term))
            elif lower.startswith(("p.", "param.")):
                parameter_conditions.append(SearchQuery._parse_condition(term[term.index(".") + 1:], term))
            else:
                keywords.append(lower)

        return SearchQuery(
            statuses=frozenset(statuses),
            metric_conditions=tuple(metric_conditions),
            parameter_conditions=tuple(parameter_conditions),
            keywords=tuple(keywords),
            include_archived=include_archived,
            ranking=ranking,
        )

    @staticmethod
    def _parse_ranking(term: str) -> Ranking:
        """UC-06 R2 / 2a: ``best:m`` picks the direction with Ranking.lower_is_better; an empty name is refused."""
        prefix, metric = term.split(":", 1)
        metric = metric.strip()
        if metric.lower().startswith(("m.", "metric.")):
            metric = metric[metric.index(".") + 1:]
        if not metric:
            raise ValidationError(f"{term!r} needs a metric name, e.g. best:precision")
        kind = prefix.lower()
        if kind == "best":
            kind = "min" if Ranking.lower_is_better(metric) else "max"
        return Ranking(metric, kind)

    @staticmethod
    def _parse_statuses(raw: str) -> set[NodeStatus]:
        """UC-06 2a: ``planned,in_progress`` → statuses; an unknown status is refused."""
        result: set[NodeStatus] = set()
        for part in raw.split(","):
            name = part.strip().upper().replace("-", "_")
            try:
                result.add(NodeStatus(name))
            except ValueError as exc:
                valid = ", ".join(s.value.lower() for s in NodeStatus)
                raise ValidationError(f"unknown status {part!r}; use one of {valid}") from exc
        return result

    @staticmethod
    def _parse_flag(raw: str) -> bool:
        """UC-06 2a: ``archived:yes`` / ``archived:no``; anything else is refused."""
        if raw in ("yes", "true", "1", "on"):
            return True
        if raw in ("no", "false", "0", "off"):
            return False
        raise ValidationError(f"archived: expects yes or no, got {raw!r}")

    @staticmethod
    def _parse_condition(body: str, term: str) -> Condition:
        """UC-06 2a: ``key<op>value`` → Condition; the first operator character ends the key."""
        index = next((i for i, ch in enumerate(body) if ch in "<>=!"), None)
        if index is None:
            raise ValidationError(f"{term!r} has no operator; use = != > >= < <=")
        key = body[:index]
        operator = next(op for op in (">=", "<=", "!=", "==", ">", "<", "=", "!") if body.startswith(op, index))
        raw_value = body[index + len(operator):]
        if not key:
            raise ValidationError(f"{term!r} has no key before the operator")
        if operator == "!":
            raise ValidationError(f"{term!r}: use != for 'not equal'")
        if not raw_value or raw_value[0] in "<>=!":
            raise ValidationError(f"{term!r} has no valid value after {operator!r}")
        return Condition(key, "==" if operator == "=" else operator, parse_scalar(raw_value))


class GraphSearchEngine:
    """Evaluates SearchQuery objects over experiment nodes (Service Provider)."""

    def search(self, nodes: Iterable[ExperimentNode], query: SearchQuery) -> list[ExperimentNode]:
        """UC-06 step 3: every node that matches all parts of ``query``, in input order.

        With a ranking (UC-06 R1) only the matching node(s) holding the best numeric value of the
        ranked metric are kept; nodes without that metric are dropped; ties are all kept.
        """
        found = [node for node in nodes if self.matches(node, query)]
        return self._best(found, query.ranking) if query.ranking else found

    def _best(self, nodes: list[ExperimentNode], ranking: Ranking) -> list[ExperimentNode]:
        """UC-06 R1 / 3c: keep the node(s) with the best numeric value; [] if nobody has the metric."""
        scored = [(node, self._lookup(node.results, ranking.metric)) for node in nodes]
        scored = [(node, float(v)) for node, v in scored if Condition._is_number(v)]
        if not scored:
            return []
        values = [v for _, v in scored]
        target = max(values) if ranking.direction == "max" else min(values)
        return [node for node, v in scored if v == target]

    def matches(self, node: ExperimentNode, query: SearchQuery) -> bool:
        """UC-06 step 3, 3a, 3b: status ∧ metric conditions ∧ parameter conditions ∧ title keywords ∧ archive filter."""
        if node.archived and not query.include_archived:
            return False
        if query.statuses and node.status not in query.statuses:
            return False
        title = node.title.lower()
        if any(keyword not in title for keyword in query.keywords):
            return False
        results, parameters = node.results, node.parameters
        if not all(c.evaluate(self._lookup(results, c.key)) for c in query.metric_conditions):
            return False
        return all(c.evaluate(self._lookup(parameters, c.key)) for c in query.parameter_conditions)

    @staticmethod
    def _lookup(values: Mapping[str, Any], key: str) -> Any:
        """Exact key first, then a case-insensitive match (``m.Accuracy`` finds ``accuracy``)."""
        if key in values:
            return values[key]
        folded = key.casefold()
        return next((v for k, v in values.items() if k.casefold() == folded), None)
