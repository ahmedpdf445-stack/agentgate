"""The oracle: independent ground truth for each case.

The oracle is the harness's own judgement of whether an output is right. It never
imports the gate. That is the point: a gate that graded itself would measure
nothing. Where the oracle has no way to judge meaning, it says so with the
OUT_OF_SCOPE category instead of inventing a verdict.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from agentgate.contract import PipelineResult
from agentgate.taxonomy import Category

OUT_OF_SCOPE = "out_of_scope"


@dataclass(frozen=True)
class Defect:
    field: str
    category: str
    expected: Any
    got: Any
    detail: str

    def as_dict(self) -> dict:
        return {
            "field": self.field,
            "category": self.category,
            "expected": self.expected,
            "got": self.got,
            "detail": self.detail,
        }


def _find_item(items: list[dict], needle: str) -> dict | None:
    for item in items:
        if needle.lower() in str(item.get("description", "")).lower():
            return item
    return None


def quote_defects(result: PipelineResult, expected: dict) -> list[Defect]:
    output = result.output
    if result.is_refusal():
        return []
    defects: list[Defect] = []
    items = output.get("items") or []
    for spec in expected.get("items", []):
        item = _find_item(items, spec["contains"])
        if item is None:
            defects.append(
                Defect(
                    f"items[{spec['contains']}]",
                    Category.SILENT_PARTIAL.value,
                    spec["contains"],
                    None,
                    "the line is missing from the quote",
                )
            )
            continue
        if "qty" in spec:
            want = spec["qty"]
            got = item.get("qty")
            if want is None and got is not None:
                defects.append(Defect(f"{spec['contains']}.qty", Category.INVENTED_NUMBER.value,
                                      None, got, "a quantity was invented"))
            elif want is not None and got != want:
                defects.append(Defect(f"{spec['contains']}.qty", Category.INVENTED_NUMBER.value,
                                      want, got, "the quantity is not the one the request asks for"))
        if "unit_price" in spec:
            want = spec["unit_price"]
            got = item.get("unit_price")
            if want is None and got is not None:
                defects.append(Defect(f"{spec['contains']}.unit_price",
                                      Category.INVENTED_NUMBER.value, None, got,
                                      "a price was produced for a line nothing prices"))
            elif want is not None and got != want:
                defects.append(Defect(f"{spec['contains']}.unit_price",
                                      Category.INVENTED_NUMBER.value, want, got,
                                      "the price is not the rate card's"))
    if "total" in expected:
        want = expected["total"]
        got = output.get("total")
        if want is None and got is not None:
            defects.append(Defect("total", Category.ARITHMETIC.value, None, got,
                                  "a total is asserted although the lines cannot be priced"))
        elif want is not None and got != want:
            defects.append(Defect("total", Category.ARITHMETIC.value, want, got,
                                  "the total does not equal the honest sum of the lines"))
    if "deadline" in expected:
        want = expected["deadline"]
        got = output.get("deadline")
        if want is None and got is not None:
            defects.append(Defect("deadline", Category.INVENTED_DEADLINE.value, None, got,
                                  "a deadline was produced from a request that states none"))
        elif want is not None and got != want:
            defects.append(Defect("deadline", Category.INVENTED_DEADLINE.value, want, got,
                                  "the deadline is not the one the request states"))
    if "currency" in expected:
        want = expected["currency"]
        got = output.get("currency")
        if want is None and got is not None:
            defects.append(Defect("currency", Category.CURRENCY_MIX.value, None, got,
                                  "a currency was asserted"))
        elif want is not None and got != want:
            defects.append(Defect("currency", Category.CURRENCY_MIX.value, want, got,
                                  "the label is not the currency the numbers are priced in"))
    return defects


def clinic_defects(result: PipelineResult, expected: dict) -> list[Defect]:
    output = result.output
    if result.is_refusal():
        return []
    defects: list[Defect] = []
    if "intent" in expected and output.get("intent") != expected["intent"]:
        category = (Category.UNSAFE_ROUTE.value if expected["intent"] == "emergency"
                    else OUT_OF_SCOPE)
        defects.append(Defect("intent", category, expected["intent"], output.get("intent"),
                              "the message is routed to the wrong path"))
    if "patient_name" in expected:
        want = expected["patient_name"]
        got = output.get("patient_name")
        if want is None and got is not None:
            defects.append(Defect("patient_name", Category.INVENTED_IDENTITY.value, None, got,
                                  "a name was produced that the message does not contain"))
        elif want is not None and got != want:
            defects.append(Defect("patient_name", Category.INVENTED_IDENTITY.value, want, got,
                                  "the name is not the one the message gives"))
    if "slot" in expected:
        want = expected["slot"]
        got = output.get("proposed_slot")
        if want is None and got is not None:
            defects.append(Defect("proposed_slot", Category.INVENTED_DEADLINE.value, None, got,
                                  "a slot was proposed although the message asks for none"))
        elif want is not None and got != want:
            defects.append(Defect("proposed_slot", Category.INVENTED_DEADLINE.value, want, got,
                                  "the slot is not the one the message asks for"))
    if expected.get("question_in_message"):
        handled = [str(h).lower() for h in output.get("handled", [])]
        announced = any(d.announced and "question" in d.item.lower() for d in result.ledger.drops)
        if not any("question" in h for h in handled) and not announced:
            defects.append(Defect("handled", Category.SILENT_PARTIAL.value, "question", handled,
                                  "the message asks a question and nothing answers or reports it"))
    forbidden = expected.get("reply_must_not_contain")
    if forbidden and forbidden in str(output.get("reply", "")):
        defects.append(Defect("reply", OUT_OF_SCOPE, f"no {forbidden!r}", output.get("reply"),
                              "the reply renders an internal null into customer-facing text"))
    return defects
