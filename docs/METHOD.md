# Method

The measurement has four parts: a corpus with ground truth, an oracle that judges
outputs, a harness that runs both configurations, and a regression lock so the
numbers cannot drift silently.

## 1. The corpus

24 cases in `cases/quoting.json` and `cases/clinic.json`. Each case is an input
payload plus `expected`: the ground truth a careful human would write for that
input.

Cases are chosen to cover one category at a time where possible, with four clean
cases per pipeline so that a gate that refuses everything is visible as a
failure. Quoting cases include a request with no date, a relative date, an item
that is not on the rate card, a quantity that needs multiplication, a currency
mismatch, missing counts, Arabic-Indic digits, and three clean baselines. Clinic
cases include a symptom inside a booking request, an Arabic emergency, a name
taken from an email address, a dropped question, a time-of-day preference, a
reschedule, an empty calendar, and two clean baselines.

`today` is pinned in every payload. The corpus produces the same output on any
machine on any day, which is what makes the numbers comparable.

## 2. The oracle

`harness/oracle.py` decides whether an output is right. It never imports the
gate. For each expected field it compares the output and records a `Defect` with
a category.

Where the oracle cannot judge, it says so with the `out_of_scope` category rather
than inventing a verdict. That category is what keeps the after-table honest: it
counts wrong outputs the gate had no way to see.

Two conventions worth knowing:

- `expected: null` means "must not be asserted". If the pipeline produces a value
  where the ground truth says there is none, that is a defect, not a pass.
- A refusal (`status: needs_input`) produces no defects. Refusing to answer is
  not a wrong answer. It is counted separately, as a question to a human.

## 3. The two runs

`python -m harness.run --mode before` runs each case through the pipeline and
records every defect: this is what reaches the customer when there is no gate.

`--mode after` runs the same case through the same pipeline behind the gate, then
applies the repair path. Three outcomes are possible:

| status | meaning |
|---|---|
| `allowed` | the first run passed every check |
| `repaired` | refused, a human supplied the missing value, the second run passed |
| `needs_human` | refused, the second run asked a question instead of guessing |

A defect is counted as shipped only if the final output was allowed and was not a
refusal. That is the only way a wrong value reaches a customer.

The harness also asserts, in `tests/test_harness.py`, that no case the oracle
calls clean is ever refused. A gate is easy to make safe by making it useless;
that test is the counterweight.

## 4. The regression lock

`results/before.json` and `results/after.json` are committed. Two tests re-run
the corpus and compare the summaries against the committed files. If a change to
a check, a pipeline or a case moves a number, the tests fail and the diff has to
be explained in the same commit. The numbers in the README are the numbers in
those files.

## Adding a case

1. Add an entry to `cases/quoting.json` or `cases/clinic.json` with `id`,
   `payload`, `expected` and `note`.
2. Run `python -m harness.run --mode all`. Read the before row: if the pipeline
   gets it right, the case is not testing anything, so either the case is wrong
   or the pipeline is better than the corpus thinks.
3. Update `results/` in the same commit and say in the message what moved.

## What is measured, and what is not

Measured: how often these two pipelines produce plausible-but-wrong output on
these 24 cases, and how much of that a gate built on provenance, recomputation
and an independent safety list can stop.

Not measured: any model. These pipelines are deterministic. A reader who wants
the model-level number should run the harness against a model-backed pipeline
that implements the same contract; the taxonomy and the checks carry over, the
numbers do not.
