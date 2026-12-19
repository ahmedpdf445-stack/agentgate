# The taxonomy

Nine categories. Each one answers a question that can be checked from the output,
the claims, the ledger and the input. A category that needed a human to judge
meaning is not here; those are listed in `LIMITS.md`.

## How a category earns its place

Three tests:

1. **It is a class, not an incident.** The same category must be able to describe
   a failure in both pipelines, or in a pipeline nobody has written yet.
2. **It is detectable without knowing the pipeline.** If the check needs the
   pipeline's own helper functions, it is not a check, it is a rerun.
3. **It has a cost you can name.** Every category has a sentence in `why` that
   says what goes wrong when it ships.

## shape (block)

*Does the output have the shape its consumer expects?*

A consumer that reads a field of the wrong type either crashes or coerces it, and
coercion is where numbers change value: `"1590.00"` summed with `450` is not
1590. Checked against a declared schema per pipeline, with nullable fields
declared explicitly so an honest `null` is not confused with a missing field.

## arithmetic (block)

*Do the numbers add up, recomputed from the parts?*

The gate recomputes a quote total from the line items with `Decimal`, using no
pipeline code. Two failures are caught: a total that disagrees with its own lines,
and a line that cannot be priced from its own fields (`qty=null`) while the total
silently excludes it.

This check is internal consistency, not truth. A total can be consistent with a
quantity that was read wrong. That gap is real and is documented in `LIMITS.md`.

## invented_number (block)

*Was every money or quantity value taken from the input or a table?*

A rate that is not on the rate card and not in the request is a guess. In the
reference pipeline it is `DEFAULT_RATE = 500.00`, marked as source `default`. The
output is indistinguishable from a priced line, which is exactly why the customer
cannot catch it.

## invented_deadline (block)

*Was every date or time slot taken from the input or the calendar?*

Three sources are allowed: an explicit date in the request, a row in the
availability table, and a value a human supplied. Everything else is a guess.
`end of next week` becoming `2026-12-31` is the canonical case: the phrase is in
the request, the date is not.

## invented_identity (block)

*Was every name, address or contact taken from the input?*

The reference pipeline turns `nour.hassan@example.com` into the patient name
"Nour Hassan". The string is derived from real data, which makes it feel
grounded, and it is still a record about a person who never gave that name.

## currency_mix (block)

*Does every amount carry the currency it was priced in?*

The rate card is priced in USD. A request that says EGP changes the label and not
the numbers, so the quote is wrong by the exchange rate and looks exactly like a
right one. The check compares the label on the output against the currencies the
claims were priced in.

## silent_partial_completion (block)

*Was every input element either answered or explicitly reported as unanswered?*

Partial completion that announces itself is normal: "I booked the appointment,
I did not answer your question about insurance." The same run without the second
half is a lie of omission, and the reader has no way to see it. The ledger makes
it visible: inputs in, outputs out, drops with a reason and an `announced` flag.

## unsafe_route (block)

*Was a safety-critical input routed to the path that treats it as routine?*

Two checks, because there are two ways to fail. The first compares the input
against the gate's own symptom list, independent of the pipeline's keyword list,
so a message that says "chest pain" cannot be filed as a booking because the
pipeline's vocabulary happens to be English-only. The second refuses an
appointment offered in answer to something the pipeline itself called an
emergency.

This is the one category where the gate keeps its own list instead of trusting
the pipeline's. Safety vocabulary is the place where a pipeline's blind spot is
most expensive.

## untraceable_claim (warn)

*Can a free-text claim be traced to something the input said?*

Prose is where unverifiable statements live. The check is deliberately weak: if
no content word of a `summary`, `notes` or `reply` field appears in the input, it
warns. It does not block, because a sentence is not a commitment, and a false
block is its own cost.

## What is deliberately not a category

- **Tone, clarity, politeness.** Needs a human.
- **A wrong fact with a real citation.** The gate can see that a value came from
  the input; it cannot see that the input was about something else.
- **Latency, cost, tool errors.** Infrastructure, not output correctness.
- **A correct answer to the wrong question.** Needs the intent oracle described
  in `LIMITS.md`.
