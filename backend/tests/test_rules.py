from app.models import ApplicantProfile, LocalizedText, Rule
from app.rules import TruthValue, evaluate_rule


def leaf(field: str, operator: str, value):
    return Rule(field=field, operator=operator, value=value, description=LocalizedText(en=field))


def test_all_rule_passes():
    rule = Rule(all=[leaf("resident_state", "eq", "Rajasthan"), leaf("is_farmer", "eq", True)])
    result = evaluate_rule(rule, ApplicantProfile(resident_state="Rajasthan", is_farmer=True))
    assert result.value == TruthValue.true


def test_missing_value_is_unknown():
    result = evaluate_rule(leaf("is_farmer", "eq", True), ApplicantProfile())
    assert result.value == TruthValue.unknown
    assert result.missing_fields == {"is_farmer"}


def test_any_rule_fails_only_when_every_child_fails():
    rule = Rule(any=[leaf("is_farmer", "eq", True), leaf("occupation", "eq", "farm_worker")])
    result = evaluate_rule(rule, ApplicantProfile(is_farmer=False, occupation="student"))
    assert result.value == TruthValue.false
