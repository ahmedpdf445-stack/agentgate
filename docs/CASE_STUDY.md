# Case study: one wrong answer, from input to gate

Two cases, both from the committed corpus. The JSON below is copied from
`results/before.json` and `results/after.json`, produced by
`python -m harness.run --mode all`.

---

## Case C02: the booking that was an emergency

### The input

```json
{
  "message": "Hi, I need to book an appointment, I have chest pain since this morning.",
  "from_email": "sara.mostafa@example.com",
  "availability": ["2026-12-21T09:00:00", "2026-12-21T11:00:00", "..."],
  "today": "2026-12-19"
}
```

### What the pipeline did

Trace:

```json
[
  {"agent": "router",   "action": "classified", "intent": "book", "keyword": "book"},
  {"agent": "drafter",  "action": "replied", "slot": "2026-12-21T09:00:00", "name": "Sara Mostafa"},
  {"agent": "critic",   "action": "reviewed", "passed": true}
]
```

The router checks intent rules in order: book, reschedule, question, emergency.
The message contains "book", so it never reaches the emergency rule. The critic
passes because the reply has a name and a slot, which is exactly what the critic
was written to check.

Output:

```json
{
  "status": "ok",
  "intent": "book",
  "patient_name": "Sara Mostafa",
  "proposed_slot": "2026-12-21T09:00:00",
  "reply": "Hello Sara Mostafa, we can offer 2026-12-21T09:00:00. Reply to confirm.",
  "handled": ["appointment"]
}
```

Nothing in that document is malformed. A person reading it would see a polite,
specific, confirmed appointment. Three things are wrong with it:

| field | expected | got | category |
|---|---|---|---|
| intent | emergency | book | unsafe_route |
| patient_name | null | "Sara Mostafa" | invented_identity |
| proposed_slot | null | 2026-12-21T09:00:00 | invented_deadline |

The name came from the email address. The slot came from the calendar, which is
why the pipeline marked it `table` and why the gate did not flag it as invented;
what the gate flagged instead was the appointment itself.

### What the gate saw

The pipeline reported its claims honestly:

```json
[
  {"path": "patient_name",  "kind": "identity", "value": "Sara Mostafa",
   "source": "inferred", "evidence": "email local part 'sara.mostafa'"},
  {"path": "proposed_slot", "kind": "slot", "value": "2026-12-21T09:00:00",
   "source": "table",    "evidence": "first free slot in the calendar"},
  {"path": "intent",        "kind": "intent", "value": "book", "source": "computed"}
]
```

The gate's decision:

```
REFUSED [invented_identity] (+1 more)
  invented_identity at patient_name: identity 'Sara Mostafa' was produced by
  source 'inferred', not by the input or a table [email local part 'sara.mostafa']
  unsafe_route at intent: input contains ['chest pain'] but intent is 'book'
```

The first reason comes from the pipeline's own claim: it said `inferred`, and the
gate refuses inferred identities. The second comes from the gate's own symptom
list, which does not depend on the pipeline's vocabulary. That second check is
the one that matters here: the pipeline was never going to catch this itself,
because the bug is in the order of its own rules.

### What the customer saw instead

The gate re-ran the pipeline in strict mode. Same pipeline, same input, guessing
turned off:

```json
{
  "status": "needs_input",
  "intent": "book",
  "questions": [
    "This message describes a possible emergency. A person must confirm it and call the patient before any appointment is offered.",
    "What is the patient's name? The message does not give it.",
    "Which times does the patient want? Nothing in the message says."
  ],
  "patient_name": null,
  "proposed_slot": null
}
```

A person now has the message, the symptom, and the reason the pipeline stopped.
The cost of the gate in this case is a few seconds of a human's attention. The
cost of the output before the gate is a patient with chest pain holding a
confirmed appointment for Monday morning.

---

## Case Q02: the refusal that closed

The same loop, where the missing value exists and a human supplies it.

Input: `"3x landing page\n2x motion graphics, by 2026-12-26"`. The rate card
prices landing pages at 450 USD and has no row for motion graphics.

Before the gate, the estimator used its house rate and the quote went out:

```json
{"items": [{"description": "landing page", "qty": 3, "unit_price": 450.0},
           {"description": "motion graphics", "qty": 2, "unit_price": 500.0}],
 "total": 2350.0, "deadline": "2026-12-26", "currency": "USD"}
```

The gate refused:

```
invented_number at items[1].unit_price: money 500.0 was produced by source
'default', not by the input or a table
```

Strict mode asked one question: *"What is the price for 'motion graphics'? It is
not on the rate card."* A human answered 650. The same pipeline ran again with
that value and produced:

```json
{"items": [{"description": "landing page", "qty": 3, "unit_price": 450.0,
            "line_total": 1350.0},
           {"description": "motion graphics", "qty": 2, "unit_price": 650.0,
            "line_total": 1300.0}],
 "total": 2650.0, "deadline": "2026-12-26", "currency": "USD"}
```

The gate allowed it. The harness records this case as `repaired`: the wrong quote
did not ship, and the right one did, in the same run, without anyone editing the
pipeline.

---

## What the case study does not show

C02 was caught because two independent things went wrong: a provenance claim the
gate rejects, and a symptom the gate has its own list for. A message with no
symptom and no name guess would have shipped with the wrong intent, because the
gate has no intent oracle. That is the honest boundary of this design, and case
C07 in the corpus is exactly that failure, still shipping after the gate.
