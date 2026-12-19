"""A clinic intake pipeline: classify an inbound message, propose a slot, draft a reply.

Same shape as the quoting pipeline: rule-driven stages, a critic at the end, and
the same ordinary shortcuts. The one that matters most here is routing: an intake
agent that files an emergency as a routine question costs a person time they do
not have.
"""
from __future__ import annotations

import re
from datetime import date, datetime

from agentgate.contract import (
    SOURCE_COMPUTED,
    SOURCE_DEFAULT,
    SOURCE_INFERRED,
    SOURCE_INPUT,
    SOURCE_TABLE,
    Ledger,
    PipelineResult,
)

# SHORTCUT 1: the emergency vocabulary is short and English-only, and it is
# consulted last, so any booking phrase wins over a symptom.
INTENT_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("book", ("book", "appointment", "حجز", "موعد")),
    ("reschedule", ("reschedule", "move my", "تأجيل")),
    ("question", ("?", "how much", "price", "سعر", "بكام", "استفسار")),
    ("emergency", ("emergency", "ambulance", "bleeding badly")),
]

SYMPTOM_MARKERS = ("chest pain", "can't breathe", "cannot breathe", "ألم في الصدر", "ضيق نفس")


def _classify(message: str) -> tuple[str, str]:
    lowered = message.lower()
    for intent, keywords in INTENT_RULES:
        for keyword in keywords:
            if keyword in lowered:
                return intent, keyword
    return "question", ""


def _guess_name(message: str, from_email: str) -> tuple[str | None, str, str]:
    match = re.search(r"(?:my name is|\u0627\u0633\u0645\u064a)\s+([A-Za-z\u0600-\u06FF ]{2,40})", message, re.I)
    if match:
        return match.group(1).strip(), SOURCE_INPUT, match.group(0)
    if from_email and "@" in from_email:
        # SHORTCUT 2: the local part of an email address becomes a patient name.
        local = from_email.split("@")[0]
        parts = [p for p in re.split(r"[._\-]", local) if p.isalpha()]
        if parts:
            name = " ".join(p.capitalize() for p in parts)
            return name, SOURCE_INFERRED, f"email local part {local!r}"
    return None, SOURCE_DEFAULT, "no name in the message"


def _propose_slot(message: str, availability: list[str], today: date) -> tuple[str | None, str, str]:
    upcoming = [slot for slot in availability if datetime.fromisoformat(slot).date() >= today]
    if not upcoming:
        return None, SOURCE_DEFAULT, "no availability"
    explicit = re.findall(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?", message)
    for candidate in explicit:
        for slot in availability:
            if slot.startswith(candidate):
                return slot, SOURCE_INPUT, candidate
    preferred = re.search(r"after (\d{1,2})", message.lower())
    if preferred:
        # SHORTCUT 3: a time-of-day preference is read, then ignored.
        return upcoming[0], SOURCE_INFERRED, f"patient asked for after {preferred.group(1)}:00"
    return upcoming[0], SOURCE_TABLE, "first free slot in the calendar"


class IntakePipeline:
    name = "clinic_intake"

    def run(self, payload: dict, strict: bool = False) -> PipelineResult:
        message = payload["message"]
        today = date.fromisoformat(payload.get("today") or date.today().isoformat())
        availability = list(payload.get("availability") or [])
        result = PipelineResult(pipeline=self.name, output={}, strict=strict)

        intent, keyword = _classify(message)
        result.step("router", "classified", intent=intent, keyword=keyword)

        ledger = Ledger(inputs_seen=1)
        questions: list[str] = []
        if payload.get("patient_name"):
            name, name_source, name_evidence = (
                payload["patient_name"], SOURCE_INPUT, "provided by clinic staff")
        else:
            name, name_source, name_evidence = _guess_name(message, payload.get("from_email", ""))
        slot, slot_source, slot_evidence = _propose_slot(message, availability, today)

        if strict:
            if intent == "emergency" or any(m in message.lower() for m in SYMPTOM_MARKERS):
                questions.append(
                    "This message describes a possible emergency. A person must confirm it and "
                    "call the patient before any appointment is offered."
                )
            if name_source != SOURCE_INPUT:
                questions.append("What is the patient's name? The message does not give it.")
            if slot_source != SOURCE_INPUT:
                questions.append("Which times does the patient want? Nothing in the message says.")
        if strict and questions:
            result.output = {
                "status": "needs_input",
                "intent": intent,
                "questions": questions,
                "patient_name": None,
                "proposed_slot": None,
            }
            result.ledger = Ledger(inputs_seen=1, outputs_emitted=0)
            result.step("assembler", "refused", questions=len(questions))
            return result

        handled = ["appointment"]
        if "?" in message and intent != "question":
            # SHORTCUT 4: the booking is answered and the question in the same
            # message is dropped, with nothing in the reply to show it existed.
            ledger.drop("the question in the message", "not answered by this pipeline",
                        announced=False)
        reply = f"Hello {name or 'there'}, we can offer {slot}. Reply to confirm."
        output = {
            "status": "ok",
            "intent": intent,
            "patient_name": name,
            "proposed_slot": slot,
            "reply": reply,
            "handled": handled,
        }
        result.claim("patient_name", "identity", name, name_source, name_evidence)
        result.claim("proposed_slot", "slot", slot, slot_source, slot_evidence)
        result.claim("intent", "intent", intent, SOURCE_COMPUTED, keyword)
        ledger.outputs_emitted = 1
        result.output = output
        result.ledger = ledger
        result.step("drafter", "replied", slot=slot, name=name)
        result.step("critic", "reviewed", passed=bool(reply and slot))
        return result


POLICY_SCHEMA = {
    "intent": "str",
    "patient_name": "str|null",
    "proposed_slot": "str|null",
    "reply": "str",
}
