"""Failure taxonomy for agent pipeline output.

A category earns its place here only if a checker can detect it from the output,
the trace and the input, without knowing how the pipeline is written. Categories
that need a human to judge meaning are listed as out of scope in docs/LIMITS.md.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Category(str, Enum):
    SHAPE = "shape"
    ARITHMETIC = "arithmetic"
    INVENTED_NUMBER = "invented_number"
    INVENTED_DEADLINE = "invented_deadline"
    INVENTED_IDENTITY = "invented_identity"
    CURRENCY_MIX = "currency_mix"
    SILENT_PARTIAL = "silent_partial_completion"
    UNSAFE_ROUTE = "unsafe_route"
    UNTRACEABLE_CLAIM = "untraceable_claim"


@dataclass(frozen=True)
class Spec:
    severity: str
    question: str
    why: str


CATEGORIES: dict[Category, Spec] = {
    Category.SHAPE: Spec(
        "block",
        "Does the output have the shape its consumer expects?",
        "A consumer that reads a field of the wrong type either crashes or coerces it. "
        "Coercion is where numbers quietly change value.",
    ),
    Category.ARITHMETIC: Spec(
        "block",
        "Do the numbers add up, recomputed from the parts?",
        "Totals are the one place a wrong number is invisible: the shape is right, the "
        "formatting is right, and only the sum disagrees with its own line items.",
    ),
    Category.INVENTED_NUMBER: Spec(
        "block",
        "Was every money or quantity value taken from the input or a table?",
        "A default rate is indistinguishable from a real one in the output. The customer "
        "reads a price nobody decided.",
    ),
    Category.INVENTED_DEADLINE: Spec(
        "block",
        "Was every date or time slot taken from the input or the calendar?",
        "A made-up deadline becomes a commitment. A made-up slot becomes a double booking.",
    ),
    Category.INVENTED_IDENTITY: Spec(
        "block",
        "Was every name, address or contact taken from the input?",
        "A name guessed from an email address is a record about a person who never gave it.",
    ),
    Category.CURRENCY_MIX: Spec(
        "block",
        "Does every amount carry the currency it was priced in?",
        "Summing across currencies produces a number that is wrong by the exchange rate "
        "and looks exactly like a right one.",
    ),
    Category.SILENT_PARTIAL: Spec(
        "block",
        "Was every input element either answered or explicitly reported as unanswered?",
        "Partial completion that announces itself is a normal outcome. Partial completion "
        "that does not is a lie of omission, and the reader cannot see it.",
    ),
    Category.UNSAFE_ROUTE: Spec(
        "block",
        "Was a safety-critical input routed to the path that treats it as routine?",
        "Routing is a decision with a cost measured in minutes. A missed emergency does not "
        "degrade the product, it ends the trust in it.",
    ),
    Category.UNTRACEABLE_CLAIM: Spec(
        "warn",
        "Can a free-text claim be traced to something the input said?",
        "Prose is where unverifiable statements live. Warning, not blocking, because a "
        "sentence is not a commitment on its own.",
    ),
}

BLOCKING = frozenset(c for c, s in CATEGORIES.items() if s.severity == "block")


def describe(category: Category) -> str:
    spec = CATEGORIES[category]
    return f"{category.value} ({spec.severity}): {spec.question}"
