from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

from .models import ApplicantProfile, ConditionResult, Language, Rule


class TruthValue(str, Enum):
    true = "true"
    false = "false"
    unknown = "unknown"


@dataclass
class Evaluation:
    value: TruthValue
    conditions: list[ConditionResult]
    missing_fields: set[str]


def _compare(actual: Any, operator: str, expected: Any) -> bool:
    if operator == "eq":
        return actual == expected
    if operator == "neq":
        return actual != expected
    if operator == "in":
        return actual in expected
    if operator == "not_in":
        return actual not in expected
    if operator == "gte":
        return actual >= expected
    if operator == "lte":
        return actual <= expected
    if operator == "gt":
        return actual > expected
    if operator == "lt":
        return actual < expected
    if operator == "truthy":
        return bool(actual)
    if operator == "falsy":
        return not bool(actual)
    raise ValueError(f"Unsupported operator: {operator}")


def evaluate_rule(rule: Rule, profile: ApplicantProfile, language: Language = Language.en) -> Evaluation:
    if rule.field is not None:
        actual = getattr(profile, rule.field, None)
        description = rule.description.resolve(language) if rule.description else rule.field.replace("_", " ")
        if actual is None:
            condition = ConditionResult(description=description, outcome="unknown", source_ids=rule.source_ids)
            return Evaluation(TruthValue.unknown, [condition], {rule.field})
        passed = _compare(actual, rule.operator, rule.value)
        condition = ConditionResult(
            description=description,
            outcome="pass" if passed else "fail",
            source_ids=rule.source_ids,
        )
        return Evaluation(TruthValue.true if passed else TruthValue.false, [condition], set())

    if rule.not_ is not None:
        child = evaluate_rule(rule.not_, profile, language)
        if child.value == TruthValue.unknown:
            return child
        inverted = TruthValue.false if child.value == TruthValue.true else TruthValue.true
        conditions = [
            condition.model_copy(update={"outcome": "fail" if condition.outcome == "pass" else "pass"})
            for condition in child.conditions
        ]
        return Evaluation(inverted, conditions, child.missing_fields)

    children = rule.all if rule.all is not None else rule.any
    evaluations = [evaluate_rule(child, profile, language) for child in children or []]
    conditions = [condition for result in evaluations for condition in result.conditions]
    missing = set().union(*(result.missing_fields for result in evaluations)) if evaluations else set()

    if rule.all is not None:
        if any(result.value == TruthValue.false for result in evaluations):
            value = TruthValue.false
        elif any(result.value == TruthValue.unknown for result in evaluations):
            value = TruthValue.unknown
        else:
            value = TruthValue.true
    else:
        if any(result.value == TruthValue.true for result in evaluations):
            value = TruthValue.true
        elif any(result.value == TruthValue.unknown for result in evaluations):
            value = TruthValue.unknown
        else:
            value = TruthValue.false

    return Evaluation(value, conditions, missing)
