"""The contract a pipeline signs with the gate.

A pipeline that wants to be gated returns a PipelineResult: its output, a claim for
every load-bearing value it wrote, a ledger of what it took in and what it did with
it, and a trace. The gate never re-runs the pipeline's own helpers to check them;
it recomputes what it can and inspects provenance for the rest.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

SOURCE_INPUT = "input"
SOURCE_TABLE = "table"
SOURCE_COMPUTED = "computed"
SOURCE_INFERRED = "inferred"
SOURCE_DEFAULT = "default"
UNTRUSTED_SOURCES = frozenset({SOURCE_INFERRED, SOURCE_DEFAULT})


@dataclass(frozen=True)
class Claim:
    """One load-bearing value in the output, with where it came from."""

    path: str
    kind: str
    value: Any
    source: str
    evidence: str = ""

    def untrusted(self) -> bool:
        return self.source in UNTRUSTED_SOURCES


@dataclass
class Drop:
    """An input element the pipeline did not answer."""

    item: str
    reason: str
    announced: bool = False


@dataclass
class Ledger:
    inputs_seen: int = 0
    outputs_emitted: int = 0
    drops: list[Drop] = field(default_factory=list)

    def drop(self, item: str, reason: str, announced: bool = False) -> None:
        self.drops.append(Drop(item=item, reason=reason, announced=announced))

    def silent_drops(self) -> list[Drop]:
        return [d for d in self.drops if not d.announced]

    def reconciles(self) -> bool:
        return self.outputs_emitted + len(self.drops) == self.inputs_seen


@dataclass
class PipelineResult:
    pipeline: str
    output: dict
    claims: list[Claim] = field(default_factory=list)
    ledger: Ledger = field(default_factory=Ledger)
    trace: list[dict] = field(default_factory=list)
    strict: bool = False

    def claim(self, path: str, kind: str, value: Any, source: str, evidence: str = "") -> None:
        self.claims.append(Claim(path=path, kind=kind, value=value, source=source, evidence=evidence))

    def step(self, agent: str, action: str, **detail: Any) -> None:
        self.trace.append({"agent": agent, "action": action, **detail})

    def is_refusal(self) -> bool:
        """A pipeline may answer 'I cannot do this without X'. That is a valid output."""
        return self.output.get("status") == "needs_input"

    def questions(self) -> list[str]:
        return list(self.output.get("questions", []) or [])
