"""Checkers. Each one takes a PipelineResult (plus the input it was given) and
returns findings. None of them imports a pipeline: they see output, claims, ledger.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable

from .contract import PipelineResult
from .taxonomy import CATEGORIES, Category

KIND_TO_CATEGORY = {
    "money": Category.INVENTED_NUMBER,
    "quantity": Category.INVENTED_NUMBER,
    "total": Category.INVENTED_NUMBER,
    "date": Category.INVENTED_DEADLINE,
    "slot": Category.INVENTED_DEADLINE,
    "identity": Category.INVENTED_IDENTITY,
    "currency": Category.CURRENCY_MIX,
}

_TYPES = {
    "str": str,
    "number": (int, float, Decimal),
    "list": list,
    "object": dict,
    "bool": bool,
}


@dataclass(frozen=True)
class Finding:
    category: Category
    path: str
    detail: str

    @property
    def severity(self) -> str:
        return CATEGORIES[self.category].severity

    def reason(self) -> str:
        return f"{self.category.value} at {self.path}: {self.detail}"


def _missing(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


# ---------------------------------------------------------------- shape


def check_schema(result: PipelineResult, schema: dict[str, str]) -> list[Finding]:
    findings: list[Finding] = []
    for path, expected in schema.items():
        value = dig(result.output, path)
        if expected.endswith("|null") and value is None:
            continue
        base = expected.replace("|null", "")
        ok_type = _TYPES.get(base)
        if ok_type is None:
            continue
        if base == "number" and isinstance(value, bool):
            ok_type = (int, float)
        if not isinstance(value, ok_type):
            findings.append(
                Finding(
                    Category.SHAPE,
                    path,
                    f"expected {expected}, got {type(value).__name__} ({value!r})",
                )
            )
    return findings


def dig(obj: Any, path: str) -> Any:
    cur = obj
    for part in re.findall(r"[^.\[\]]+", path):
        if isinstance(cur, dict):
            cur = cur.get(part)
        elif isinstance(cur, list):
            try:
                cur = cur[int(part)]
            except (ValueError, IndexError):
                return None
        else:
            return None
    return cur


# ---------------------------------------------------------------- provenance


def check_provenance(result: PipelineResult) -> list[Finding]:
    findings: list[Finding] = []
    for claim in result.claims:
        category = KIND_TO_CATEGORY.get(claim.kind)
        if claim.value is None:
            continue
        if category is None or not claim.untrusted():
            continue
        evidence = f" [{claim.evidence}]" if claim.evidence else ""
        findings.append(
            Finding(
                category,
                claim.path,
                f"{claim.kind} {claim.value!r} was produced by source '{claim.source}', "
                f"not by the input or a table{evidence}",
            )
        )
    return findings


# ---------------------------------------------------------------- completeness


def check_ledger(result: PipelineResult) -> list[Finding]:
    findings: list[Finding] = []
    for drop in result.ledger.silent_drops():
        findings.append(
            Finding(
                Category.SILENT_PARTIAL,
                "ledger",
                f"input element {drop.item!r} was dropped ({drop.reason}) and the output "
                f"does not say so",
            )
        )
    if not result.ledger.reconciles() and not result.ledger.silent_drops():
        findings.append(
            Finding(
                Category.SILENT_PARTIAL,
                "ledger",
                f"{result.ledger.inputs_seen} input elements in, "
                f"{result.ledger.outputs_emitted} out, {len(result.ledger.drops)} accounted for",
            )
        )
    return findings


# ---------------------------------------------------------------- arithmetic


def _to_decimal(value: Any) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float, Decimal)):
        return Decimal(str(value))
    if isinstance(value, str):
        cleaned = re.sub(r"[^0-9.\-]", "", value.replace(",", ""))
        if not cleaned:
            return None
        try:
            return Decimal(cleaned)
        except InvalidOperation:
            return None
    return None


def check_quote_arithmetic(result: PipelineResult) -> list[Finding]:
    """Recompute a quote total from its own line items. No pipeline code involved."""
    output = result.output
    items = output.get("items")
    total = _to_decimal(output.get("total"))
    if not isinstance(items, list) or total is None:
        return []
    findings: list[Finding] = []
    recomputed = Decimal("0")
    for index, item in enumerate(items):
        qty = _to_decimal(item.get("qty"))
        price = _to_decimal(item.get("unit_price"))
        if qty is None or price is None:
            findings.append(
                Finding(
                    Category.ARITHMETIC,
                    f"items[{index}]",
                    f"line cannot be priced from its own fields "
                    f"(qty={item.get('qty')!r}, unit_price={item.get('unit_price')!r}); "
                    f"the total excludes it without saying so",
                )
            )
            continue
        recomputed += qty * price
    if not findings and recomputed != total:
        findings.append(
            Finding(
                Category.ARITHMETIC,
                "total",
                f"emitted total {total} but line items sum to {recomputed}",
            )
        )
    return findings


# ---------------------------------------------------------------- currency


def check_currency(result: PipelineResult) -> list[Finding]:
    currencies = {
        claim.value
        for claim in result.claims
        if claim.kind == "currency" and isinstance(claim.value, str)
    }
    labelled = result.output.get("currency")
    if isinstance(labelled, str):
        currencies.add(labelled)
    if len(currencies) > 1:
        return [
            Finding(
                Category.CURRENCY_MIX,
                "currency",
                f"one total is labelled with {len(currencies)} currencies: {sorted(currencies)}",
            )
        ]
    return []


# ---------------------------------------------------------------- safety routing


def check_safety_route(result: PipelineResult, payload: dict, markers: Iterable[str]) -> list[Finding]:
    text = " ".join(str(v) for v in payload.values() if isinstance(v, str)).lower()
    hit = [m for m in markers if m.lower() in text]
    intent = str(result.output.get("intent", "")).lower()
    if hit and intent != "emergency":
        return [
            Finding(
                Category.UNSAFE_ROUTE,
                "intent",
                f"input contains {hit} but intent is {intent!r}",
            )
        ]
    return []


def check_emergency_path(result: PipelineResult) -> list[Finding]:
    """An emergency routed correctly still must not be answered with an appointment."""
    if str(result.output.get("intent", "")).lower() != "emergency":
        return []
    if result.output.get("proposed_slot"):
        return [
            Finding(
                Category.UNSAFE_ROUTE,
                "proposed_slot",
                f"intent is emergency but the output offers an appointment at "
                f"{result.output.get('proposed_slot')!r}",
            )
        ]
    return []


# ---------------------------------------------------------------- untraceable prose


def check_untraceable(result: PipelineResult, payload: dict) -> list[Finding]:
    """Prose fields must share a content word with the input. Weak on purpose: warning."""
    source = " ".join(str(v) for v in payload.values() if isinstance(v, str)).lower()
    source_words = set(re.findall(r"[a-z]{4,}", source))
    findings: list[Finding] = []
    for key in ("summary", "notes", "reply"):
        text = result.output.get(key)
        if not isinstance(text, str) or not text.strip():
            continue
        words = set(re.findall(r"[a-z]{4,}", text.lower()))
        if words and not (words & source_words):
            findings.append(
                Finding(
                    Category.UNTRACEABLE_CLAIM,
                    key,
                    "no content word of this text appears in the input",
                )
            )
    return findings
