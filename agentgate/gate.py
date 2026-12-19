"""The gate: classify a run, refuse it with a named reason, or let it through.

The gate is pipeline-agnostic. It is configured with a Policy per pipeline: the
schema the output must satisfy, the safety markers it will not let slide, and which
checks apply. It returns a Decision that carries the findings, a one-line named
reason for every blocking finding, and the evidence behind it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from . import checks
from .contract import PipelineResult
from .taxonomy import BLOCKING, CATEGORIES, Category


@dataclass
class Policy:
    name: str
    schema: dict[str, str]
    safety_markers: tuple[str, ...] = ()
    arithmetic: bool = False

    def run_checks(self, result: PipelineResult, payload: dict) -> list[checks.Finding]:
        findings: list[checks.Finding] = []
        if result.is_refusal():
            findings.extend(_check_refusal(result))
            return findings
        findings.extend(checks.check_schema(result, self.schema))
        findings.extend(checks.check_provenance(result))
        findings.extend(checks.check_ledger(result))
        findings.extend(checks.check_currency(result))
        if self.arithmetic:
            findings.extend(checks.check_quote_arithmetic(result))
        if self.safety_markers:
            findings.extend(checks.check_safety_route(result, payload, self.safety_markers))
            findings.extend(checks.check_emergency_path(result))
        findings.extend(checks.check_untraceable(result, payload))
        return findings


def _check_refusal(result: PipelineResult) -> list[checks.Finding]:
    """An honest 'I need X' is a valid output, but only if it names X."""
    if not result.questions():
        return [
            checks.Finding(
                Category.SHAPE,
                "questions",
                "output declares status=needs_input but asks for nothing, so it is a dead end",
            )
        ]
    return []


@dataclass
class Decision:
    allowed: bool
    findings: list[checks.Finding] = field(default_factory=list)
    refusal_kind: str = ""  # "blocked" | "needs_input" | ""

    def blocking(self) -> list[checks.Finding]:
        return [f for f in self.findings if f.category in BLOCKING]

    def warnings(self) -> list[checks.Finding]:
        return [f for f in self.findings if f.category not in BLOCKING]

    def reasons(self) -> list[str]:
        return [f.reason() for f in self.blocking()]

    def headline(self) -> str:
        blocking = self.blocking()
        if not blocking:
            return "ALLOWED"
        first = blocking[0]
        more = f" (+{len(blocking) - 1} more)" if len(blocking) > 1 else ""
        return f"REFUSED [{first.category.value}]{more}"

    def summary(self) -> str:
        if self.allowed:
            if self.refusal_kind == "needs_input":
                return "ALLOWED (pipeline asked for input instead of guessing)"
            return "ALLOWED"
        return "; ".join(self.reasons())


@dataclass
class GateRun:
    pipeline: str
    first: PipelineResult
    first_decision: Decision
    repaired: PipelineResult | None = None
    final_decision: Decision | None = None
    status: str = ""  # allowed | repaired | needs_human

    def __post_init__(self) -> None:
        if self.final_decision is None:
            self.final_decision = self.first_decision
        if not self.status:
            self.status = "allowed" if self.final_decision.allowed else "needs_human"


class Gate:
    def __init__(self, policy: Policy):
        self.policy = policy

    def evaluate(self, result: PipelineResult, payload: dict) -> Decision:
        findings = self.policy.run_checks(result, payload)
        blocking = [f for f in findings if f.category in BLOCKING]
        if result.is_refusal():
            return Decision(allowed=not blocking, findings=findings, refusal_kind="needs_input")
        return Decision(allowed=not blocking, findings=findings, refusal_kind="blocked" if blocking else "")

    def run(
        self,
        pipeline: Any,
        payload: dict,
        repair: Callable[[Any, dict], PipelineResult] | None = None,
    ) -> GateRun:
        first = pipeline.run(payload)
        decision = self.evaluate(first, payload)
        run = GateRun(pipeline=pipeline.name, first=first, first_decision=decision)
        if decision.allowed:
            run.status = "allowed"
            return run
        repair = repair or (lambda p, payload: p.run(payload, strict=True))
        repaired = repair(pipeline, payload)
        second = self.evaluate(repaired, payload)
        run.repaired = repaired
        run.final_decision = second
        if second.allowed and repaired.is_refusal():
            run.status = "needs_human"
        elif second.allowed:
            run.status = "repaired"
        else:
            run.status = "needs_human"
        return run
