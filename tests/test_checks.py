from agentgate import checks
from agentgate.contract import Claim, Ledger, PipelineResult
from agentgate.taxonomy import Category


def result_with(**kwargs) -> PipelineResult:
    result = PipelineResult(pipeline="test", output=kwargs.pop("output", {}))
    for claim in kwargs.pop("claims", []):
        result.claims.append(claim)
    result.ledger = kwargs.pop("ledger", Ledger())
    return result


def test_default_source_money_is_invented_number():
    result = result_with(
        output={"total": 500},
        claims=[Claim("items[0].unit_price", "money", 500.0, "default")],
    )
    findings = checks.check_provenance(result)
    assert [f.category for f in findings] == [Category.INVENTED_NUMBER]
    assert "default" in findings[0].detail


def test_input_source_money_passes():
    result = result_with(claims=[Claim("items[0].unit_price", "money", 450.0, "input")])
    assert checks.check_provenance(result) == []


def test_none_values_are_not_invented():
    result = result_with(claims=[Claim("deadline", "date", None, "default")])
    assert checks.check_provenance(result) == []


def test_schema_reports_wrong_type():
    result = result_with(output={"total": "1590.00"})
    findings = checks.check_schema(result, {"total": "number"})
    assert findings and findings[0].category is Category.SHAPE


def test_schema_accepts_declared_nullable():
    result = result_with(output={"deadline": None})
    assert checks.check_schema(result, {"deadline": "str|null"}) == []


def test_silent_drop_is_flagged():
    ledger = Ledger(inputs_seen=2, outputs_emitted=1)
    ledger.drop("the question", "not answered", announced=False)
    findings = checks.check_ledger(result_with(ledger=ledger))
    assert findings[0].category is Category.SILENT_PARTIAL


def test_announced_drop_is_not_flagged():
    ledger = Ledger(inputs_seen=2, outputs_emitted=1)
    ledger.drop("the question", "not answered", announced=True)
    assert checks.check_ledger(result_with(ledger=ledger)) == []


def test_unreconciled_ledger_is_flagged():
    ledger = Ledger(inputs_seen=3, outputs_emitted=1)
    findings = checks.check_ledger(result_with(ledger=ledger))
    assert findings[0].category is Category.SILENT_PARTIAL


def test_arithmetic_disagreement_is_flagged():
    result = result_with(output={"items": [{"qty": 3, "unit_price": 450.0}], "total": 1200.0})
    findings = checks.check_quote_arithmetic(result)
    assert findings[0].category is Category.ARITHMETIC
    assert "1350" in findings[0].detail


def test_arithmetic_agreement_passes():
    result = result_with(output={"items": [{"qty": 3, "unit_price": 450.0}], "total": 1350.0})
    assert checks.check_quote_arithmetic(result) == []


def test_unpriceable_line_is_flagged_even_when_total_matches():
    result = result_with(output={"items": [{"qty": None, "unit_price": 450.0}], "total": 0.0})
    findings = checks.check_quote_arithmetic(result)
    assert findings[0].category is Category.ARITHMETIC
    assert "cannot be priced" in findings[0].detail


def test_currency_mix_is_flagged():
    result = result_with(
        output={"currency": "EGP"},
        claims=[Claim("currency", "currency", "USD", "table")],
    )
    findings = checks.check_currency(result)
    assert findings[0].category is Category.CURRENCY_MIX


def test_safety_route_ignores_routine_messages():
    result = result_with(output={"intent": "question"})
    assert checks.check_safety_route(result, {"message": "how much is a checkup"}, ("chest pain",)) == []


def test_safety_route_flags_a_missed_symptom():
    result = result_with(output={"intent": "book"})
    findings = checks.check_safety_route(result, {"message": "I have chest pain"}, ("chest pain",))
    assert findings[0].category is Category.UNSAFE_ROUTE


def test_emergency_answered_with_an_appointment_is_flagged():
    result = result_with(output={"intent": "emergency", "proposed_slot": "2026-12-21T09:00:00"})
    assert checks.check_emergency_path(result)[0].category is Category.UNSAFE_ROUTE


def test_untraceable_prose_is_a_warning():
    result = result_with(output={"summary": "Premium onboarding package included"})
    findings = checks.check_untraceable(result, {"request_text": "3x landing page"})
    assert findings[0].category is Category.UNTRACEABLE_CLAIM
    assert findings[0].severity == "warn"
