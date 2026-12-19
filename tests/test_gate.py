from agentgate.contract import Claim, PipelineResult
from agentgate.gate import Gate, Policy
from agentgate.taxonomy import Category

POLICY = Policy(name="test", schema={"total": "number"}, arithmetic=True)


class FakePipeline:
    name = "fake"

    def __init__(self, strict_output: dict | None = None):
        self.strict_output = strict_output

    def run(self, payload: dict, strict: bool = False) -> PipelineResult:
        if strict and self.strict_output is not None:
            return PipelineResult(pipeline=self.name, output=self.strict_output, strict=True)
        result = PipelineResult(
            pipeline=self.name,
            output={"total": payload.get("total", 1350.0),
                    "items": [{"qty": 3, "unit_price": 450.0}]},
        )
        result.claim("total", "total", result.output["total"], "computed")
        return result


def test_clean_run_is_allowed():
    decision = Gate(POLICY).evaluate(FakePipeline().run({}), {})
    assert decision.allowed
    assert decision.headline() == "ALLOWED"


def test_invented_value_is_refused_with_a_named_reason():
    result = FakePipeline().run({"total": 500.0})
    result.claims = [Claim("total", "total", 500.0, "default")]
    decision = Gate(POLICY).evaluate(result, {})
    assert not decision.allowed
    assert "invented_number" in decision.headline()
    assert "source 'default'" in decision.reasons()[0]


def test_refusal_without_questions_is_itself_a_failure():
    result = PipelineResult(pipeline="fake", output={"status": "needs_input", "questions": []})
    decision = Gate(POLICY).evaluate(result, {})
    assert not decision.allowed
    assert decision.blocking()[0].category is Category.SHAPE


def test_refusal_with_questions_is_allowed():
    result = PipelineResult(
        pipeline="fake",
        output={"status": "needs_input", "questions": ["What is the deadline?"]},
    )
    decision = Gate(POLICY).evaluate(result, {})
    assert decision.allowed
    assert decision.refusal_kind == "needs_input"


def test_run_escalates_when_the_repair_has_nothing_to_add():
    pipeline = FakePipeline(strict_output={"status": "needs_input", "questions": ["Which deadline?"]})
    run = Gate(POLICY).run(pipeline, {"total": 500.0})
    assert run.status == "needs_human"
    assert run.final_decision.allowed
    assert run.first_decision.allowed is False


def test_run_repairs_when_a_human_supplies_the_missing_value():
    pipeline = FakePipeline()
    run = Gate(POLICY).run(
        pipeline,
        {"total": 500.0},
        repair=lambda p, payload: p.run({**payload, "total": 1350.0}),
    )
    assert run.status == "repaired"
    assert run.final_decision.allowed


def test_warnings_do_not_block():
    result = FakePipeline().run({})
    result.output["summary"] = "Premium onboarding package included"
    policy = Policy(name="test", schema={"total": "number"})
    decision = Gate(policy).evaluate(result, {"request_text": "3x landing page"})
    assert decision.warnings()
    assert decision.allowed
