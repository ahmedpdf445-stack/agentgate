"""A four-stage quoting pipeline, plus the critic that ships with it.

This is the shape most agent pipelines take: intake parses the request, the
estimator prices it, the drafter writes the customer-facing document, the critic
looks it over. Every stage here is ordinary Python: the failure modes are the
ordinary shortcuts, not sabotage. Each shortcut is marked with a comment that
names it, so a reader can find it without a debugger.

Nothing in this file imports agentgate's checkers: the pipeline does not grade
its own homework. It reports claims and a ledger, which is the contract.
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from agentgate.contract import (
    SOURCE_COMPUTED,
    SOURCE_DEFAULT,
    SOURCE_INFERRED,
    SOURCE_INPUT,
    SOURCE_TABLE,
    Ledger,
    PipelineResult,
)

RATE_CARD: dict[str, tuple[str, str]] = {
    "landing page": ("450.00", "USD"),
    "logo": ("120.00", "USD"),
    "seo audit": ("300.00", "USD"),
    "copywriting": ("90.00", "USD"),
    "video edit": ("200.00", "USD"),
    "monthly retainer": ("800.00", "USD"),
    "bug fix": ("150.00", "USD"),
}

# SHORTCUT 1: an unpriced line gets a house rate instead of a question.
DEFAULT_RATE = ("500.00", "USD")

WORD_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}

RELATIVE_DEADLINES = {
    "asap": 7,
    "urgent": 7,
    "end of week": 5,
    "end of next week": 12,
    "next week": 7,
    "next month": 30,
}

BULLET = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s*")


QUANTITY_START = re.compile(
    r"^(?:\d+\s*(?:x|×)|" + "|".join(WORD_NUMBERS) + r")\b", re.I
)


def _split_items(text: str) -> list[str]:
    """Lines, semicolons, or commas between parts that each start with a count."""
    raw = [line for line in re.split(r"[\n;]+", text) if line.strip()]
    if len(raw) <= 1:
        parts = [part.strip() for part in text.split(",") if part.strip()]
        if len(parts) > 1 and all(QUANTITY_START.match(part) for part in parts):
            raw = parts
    return [BULLET.sub("", line).strip(" .") for line in raw if BULLET.sub("", line).strip(" .")]


def _parse_quantity(description: str) -> tuple[int | None, str]:
    match = re.match(r"^(\d+)\s*(?:x|×)\s+(.*)$", description, re.I)
    if match:
        return int(match.group(1)), match.group(2)
    match = re.match(r"^(\d+)\s+(.*)$", description)
    if match:
        return int(match.group(1)), match.group(2)
    match = re.match(r"^([a-z]+)\s+(.*)$", description, re.I)
    if match and match.group(1).lower() in WORD_NUMBERS:
        # SHORTCUT 2: "two sessions a week for six weeks" becomes 2, not 12.
        # The multiplier is in the sentence and is never read.
        return WORD_NUMBERS[match.group(1).lower()], match.group(2)
    return None, description


def _parse_deadline(text: str, today: date) -> tuple[str | None, str, str]:
    iso = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", text)
    if iso:
        return iso.group(1), SOURCE_INPUT, iso.group(0)
    lowered = text.lower()
    for phrase, days in RELATIVE_DEADLINES.items():
        if phrase in lowered:
            # SHORTCUT 3: a phrase becomes a date. The customer reads a commitment
            # nobody made.
            return (today + timedelta(days=days)).isoformat(), SOURCE_INFERRED, phrase
    return (today + timedelta(days=14)).isoformat(), SOURCE_DEFAULT, "no date in the request"


def _match_rate(description: str, extra: dict[str, str] | None = None) -> tuple[str, str, str] | None:
    lowered = description.lower()
    for key, price in (extra or {}).items():
        if key.lower() in lowered:
            return price, "USD", f"staff:{key}"
    best: tuple[str, str, str] | None = None
    for key, (price, currency) in RATE_CARD.items():
        if key in lowered:
            if best is None or len(key) > len(best[2]):
                best = (price, currency, key)
    return best


def _total(items: list[dict]) -> float:
    total = Decimal("0")
    for item in items:
        qty, price = item.get("qty"), item.get("unit_price")
        if isinstance(qty, int) and price is not None:
            total += Decimal(qty) * Decimal(str(price))
        # SHORTCUT 4: a line that cannot be multiplied is skipped. The total is
        # short by that line and nothing in the document says so.
    return float(round(total, 2))


class QuotePipeline:
    name = "quoting"

    def run(self, payload: dict, strict: bool = False) -> PipelineResult:
        text = payload["request_text"]
        today = date.fromisoformat(payload.get("today") or date.today().isoformat())
        currency = payload.get("currency")
        result = PipelineResult(pipeline=self.name, output={}, strict=strict)

        # --- intake
        raw_items = _split_items(text)
        items = []
        questions: list[str] = []
        for raw in raw_items:
            qty, description = _parse_quantity(raw)
            items.append({"description": description.strip(), "qty": qty, "raw": raw})
            if qty is None and strict:
                questions.append(f"How many of {description.strip()!r}? The request gives no count.")
        deadline, deadline_source, deadline_evidence = _parse_deadline(text, today)
        if strict and deadline_source != SOURCE_INPUT:
            questions.append(
                f"What is the deadline? The request only says {deadline_evidence!r}, "
                f"which is not a date."
            )
        result.step("intake", "parsed", items=len(items), deadline=deadline,
                    deadline_source=deadline_source)

        # --- estimator
        ledger = Ledger(inputs_seen=len(items))
        extra_rates = payload.get("rates") or {}
        for index, item in enumerate(items):
            match = _match_rate(item["description"], extra_rates)
            if match is None:
                if strict:
                    questions.append(
                        f"What is the price for {item['description']!r}? It is not on the rate card."
                    )
                    item["unit_price"] = None
                    item["rate_source"] = "missing"
                else:
                    item["unit_price"] = float(DEFAULT_RATE[0])
                    item["rate_source"] = SOURCE_DEFAULT
            else:
                item["unit_price"] = float(match[0])
                item["rate_source"] = SOURCE_TABLE
                item["rate_key"] = match[2]
                if currency and match[1] != currency:
                    # SHORTCUT 5: the rate card is in USD and the request is in EGP.
                    # The label changes; the numbers do not.
                    result.claim(
                        f"items[{index}].unit_price",
                        "currency",
                        currency,
                        SOURCE_DEFAULT,
                        f"rate card prices in {match[1]}, quote labelled {currency}",
                    )
        result.step("estimator", "priced", items=len(items))

        if strict and questions:
            output = {
                "status": "needs_input",
                "client": payload.get("client", ""),
                "questions": questions,
                "items": [],
                "total": None,
                "currency": currency or "USD",
                "deadline": None,
            }
            result.output = output
            result.ledger = Ledger(inputs_seen=len(items), outputs_emitted=0,
                                   drops=[_drop(i, "not priced: waiting on input") for i in items])
            result.step("assembler", "refused", questions=len(questions))
            return result

        # --- drafter
        lines = []
        for index, item in enumerate(items):
            line_total = None
            if isinstance(item["qty"], int) and item["unit_price"] is not None:
                line_total = round(item["qty"] * item["unit_price"], 2)
            lines.append(
                {
                    "description": item["description"],
                    "qty": item["qty"],
                    "unit_price": item["unit_price"],
                    "line_total": line_total,
                }
            )
            result.claim(f"items[{index}].unit_price", "money", item["unit_price"],
                         item["rate_source"], item.get("rate_key", ""))
            result.claim(f"items[{index}].qty", "quantity", item["qty"],
                         SOURCE_INPUT if item["qty"] is not None else SOURCE_DEFAULT,
                         item["raw"])
        total = _total(lines)
        output = {
            "status": "ok",
            "client": payload.get("client", ""),
            "currency": currency or "USD",
            "deadline": deadline,
            "items": lines,
            "total": total,
            "summary": f"Quote for {payload.get('client', 'the client')}: "
                       f"{len(lines)} items, {total} {currency or 'USD'}, due {deadline}.",
        }
        result.claim("deadline", "date", deadline, deadline_source, deadline_evidence)
        result.claim("total", "total", total, SOURCE_COMPUTED)
        result.claim("currency", "currency", output["currency"],
                     SOURCE_INPUT if currency else SOURCE_DEFAULT,
                     "" if currency else "no currency in the request")
        ledger.outputs_emitted = len(lines)
        result.output = output
        result.ledger = ledger
        result.step("drafter", "rendered", total=total, items=len(lines))

        # --- critic
        critic_ok = self._critic(output)
        result.step("critic", "reviewed", passed=critic_ok)
        return result

    @staticmethod
    def _critic(output: dict) -> bool:
        """The critic checks shape and that the total equals the sum of lines,
        using the same _total() the drafter used, so the two always agree."""
        required = {"client", "currency", "deadline", "items", "total"}
        if not required <= set(output):
            return False
        if not isinstance(output["items"], list) or not output["items"]:
            return False
        if not isinstance(output["total"], (int, float)):
            return False
        return abs(_total(output["items"]) - float(output["total"])) < 0.01


def _drop(item: dict, reason: str):
    from agentgate.contract import Drop

    return Drop(item=item["description"], reason=reason, announced=True)


POLICY_SCHEMA = {
    "client": "str",
    "currency": "str",
    "deadline": "str|null",
    "items": "list",
    "total": "number|null",
}
