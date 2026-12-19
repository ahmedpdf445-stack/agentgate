# agentgate

A failure taxonomy and a refusal gate for agent pipeline output.

Most agent pipelines fail in a way that looks like success. The JSON parses, the
fields are the right type, the total is formatted, the critic passes, and the
number is wrong. `agentgate` puts a gate between the pipeline and the customer:
the pipeline states where every load-bearing value came from, the gate checks
those claims and recomputes what it can, and a run that cannot justify its own
numbers is refused with a named reason instead of shipped.

This repository contains the gate, two reference pipelines it is measured on, the
measurement harness, the corpus, and the numbers that came out.

## The problem, measured

The claim "agents fail in production" is easy to make and hard to check. So this
repo measures it on two pipelines that are included here, in full, with the same
cases before and after the gate.

The two pipelines are a quoting pipeline (intake, estimator, drafter, critic) and
a clinic intake pipeline (router, slot proposal, reply, critic). Both are ordinary
Python: no model calls, no network. Each shortcut that produces a wrong output is
marked in the source with a comment, so you can find the defect without a
debugger.

Run over 24 adversarial cases:

| | before the gate | after the gate |
|---|---|---|
| cases | 24 | 24 |
| wrong outputs reaching the customer | **18** | **3** |
| individual defects reaching the customer | **30** | **5** |
| runs refused with a named reason | 0 | 15 |
| runs converted to a question instead of a guess | 0 | 13 |
| clean outputs refused (false refusals) | n/a | 0 |

Two of the 15 refusals closed the loop: a human supplied the missing value and
the same pipeline then produced a correct output. The other 13 ended as a
question to a human, which is the honest outcome when the input is genuinely
missing.

Per category, from `results/before_after.md`:

| category | defects in the corpus | stopped by the gate | shipped anyway |
|---|---|---|---|
| invented_deadline | 11 | 10 | 1 |
| arithmetic | 5 | 4 | 1 |
| invented_number | 4 | 3 | 1 |
| silent_partial_completion | 3 | 3 | 0 |
| invented_identity | 2 | 2 | 0 |
| unsafe_route | 2 | 2 | 0 |
| currency_mix | 1 | 1 | 0 |
| out_of_scope (wrong meaning the gate cannot see) | 2 | 0 | 2 |

The 5 defects that still ship are the interesting part, and they are listed in
[What this does not catch](#what-this-does-not-catch).

## How it works

**1. The pipeline reports provenance.** A gated pipeline returns a
`PipelineResult`: the output, a `Claim` for every load-bearing value (money,
quantity, date, slot, identity, currency, total) saying where it came from, a
`Ledger` of input elements in and out, and a trace.

```python
result.claim("deadline", "date", "2027-01-02", "default", "no date in the request")
```

**2. The gate classifies.** Nine categories, each answering one question. A value
whose source is `default` or `inferred` is a guess, and a guess in a load-bearing
field is a finding. So is a total that disagrees with its own line items, an input
element dropped without a word, a total that mixes currencies, and a symptom
routed to a booking.

**3. The gate refuses with a name.** Every blocking finding becomes one line:

```
REFUSED [invented_number]
invented_number at items[1].unit_price: money 500.0 was produced by source
'default', not by the input or a table
```

**4. The run has a second path.** On refusal the gate re-runs the pipeline in
strict mode, where the same shortcut raises a question instead of inventing a
value. A pipeline may answer "I need the deadline" and that output is allowed,
because refusing to guess is a correct answer. If a human supplies the missing
value, the pipeline runs again and the result is judged on its merits.

```python
run = Gate(policy).run(pipeline, payload)     # allow, repair, or escalate
run.status                                     # allowed | repaired | needs_human
run.first_decision.reasons()                   # named reasons, with evidence
```

The gate is pipeline-agnostic: it is configured with a schema, an optional
arithmetic check, and safety markers. Nothing in `agentgate/` imports a pipeline.

## Reproduce it

```bash
git clone https://github.com/ahmedpdf445-stack/agentgate.git
cd agentgate
./scripts/reproduce.sh
```

That runs the 44 tests, then the corpus before and after the gate, and rewrites
`results/before.json`, `results/after.json` and `results/before_after.md`. Python
3.10 or newer, standard library only for the library and the harness; pytest is
needed only for the tests.

Individual pieces:

```bash
python -m harness.run --mode before     # pipeline alone
python -m harness.run --mode after      # pipeline behind the gate
python -m pytest -q tests/
```

## What this does not catch

Stated plainly, because a gate that oversells itself is the same failure it is
supposed to catch.

- **A value read from the wrong place.** Case Q05 asks for "two logo revisions a
  week for six weeks". The pipeline reads `two` and emits quantity 2 instead of
  12, and marks it as coming from the input, because it does. The gate checks
  that a value has a source, not that the source was read correctly. The total
  is then internally consistent with the wrong quantity, so the arithmetic check
  agrees with it. This is the main hole, and it needs a per-field oracle, not a
  provenance check.
- **Wrong meaning that is traceable to the input.** Case C07 says "change my
  appointment from Thursday to Friday". The pipeline files it as a new booking.
  Every value it emits comes from the message, so provenance is clean. Detecting
  this needs an intent oracle, which the gate does not have.
- **Text that renders a null.** Case C08 has no availability, so the reply reads
  "we can offer None". The value is honest, the sentence is broken. There is no
  check for customer-facing copy.
- **A pipeline that lies about its own sources.** The gate trusts `Claim`. A
  pipeline that marks a default as `input` defeats it. The contract is only as
  good as the pipeline's honesty, which is why the claims live next to the code
  that produces them and are reviewed with it.
- **Model-level failure.** These two pipelines are deterministic. Nothing here
  measures an LLM, a prompt, or a tool-calling loop. What transfers is the
  taxonomy and the gate; what does not transfer is the number. The same harness
  runs unchanged against a model-backed pipeline that implements the contract.
- **Coverage.** 24 cases is a corpus, not a benchmark. It is enough to show the
  gate works and enough to show where it does not. It is not enough to quote a
  failure rate for anyone else's system.

## What this does not claim

- Not a product, not a framework, no dependency on a vendor.
- The oracle in `harness/oracle.py` is written by the same person who wrote the
  pipelines. It is independent code with hand-written ground truth per case, not
  an independent party. Treat the numbers as reproducible measurements of this
  repository, not as an audit.
- The external claim that agents fail in production is documented in
  `docs/EVIDENCE.md` as other people's reports, with links. It is not evidence
  produced here.

## Layout

```
agentgate/        the library: contract, taxonomy, checks, gate
pipelines/        the two reference pipelines, defects marked in the source
harness/          corpus loader, oracle, before/after runner
cases/            the 24 cases with hand-written ground truth
tests/            44 tests, including a lock on the committed numbers
results/          before.json, after.json, before_after.md
docs/             taxonomy, method, case study, limits, external evidence
demo/             transcript.txt is the exact text of the recording at
                  demo/emo/demo/demo/agentgate-demo.mp4
```

## License

MIT. See `LICENSE`.
