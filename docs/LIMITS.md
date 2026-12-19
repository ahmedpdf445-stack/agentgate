# What this does not catch

Written before the marketing would be. Every item here is a failure the corpus
contains, or a failure the design cannot see at all.

## 1. A value read from the wrong span

Case Q05: "two logo revisions a week for six weeks". The pipeline reads `two`,
emits quantity 2, and marks it `source: input` with the evidence string
`two logo revisions a week for six weeks`. Both statements are true. The value is
still wrong, and the total is internally consistent with it, so the arithmetic
check agrees.

The gate checks that a value has a source. It does not check that the source was
read correctly. Closing this needs a per-field oracle that knows what "two
revisions a week for six weeks" means, which is a different piece of software.

This is the largest hole in the design and it ships: one quantity defect and one
arithmetic defect in the after-table come from this single case.

## 2. Wrong meaning that is traceable to the input

Case C07: "I'd like to change my appointment from Thursday to Friday." The
pipeline files a new booking and offers the first free slot. Every value comes
from the message or the calendar, so provenance is clean, and there is no safety
marker, so the gate lets it through.

An intent oracle would catch it. This gate does not have one, and building one
that generalises is the hard part of the problem, not the easy part.

## 3. Customer-facing text

Case C08: no availability, so the reply reads "we can offer None". Every value is
honest. The sentence is broken. There is no check for copy quality, and there
should not be a blocking one: tone is a human judgement.

## 4. A pipeline that misreports its sources

The gate trusts `Claim`. A pipeline that marks a default as `input` defeats every
provenance check in this repository. The contract assumes the claims are written
by the code that produces the values, reviewed with that code, and not generated
by a second model that has its own reasons to be wrong.

## 5. Anything about a model

The two pipelines here are deterministic. This repository measures a taxonomy and
a gate, not an LLM. A reader who wants the model-level number has to run the
harness against a model-backed pipeline that implements the contract. The
taxonomy transfers; the numbers do not.

## 6. Coverage

24 cases is a corpus, not a benchmark. It is large enough to show that the gate
works and large enough to show where it does not. It is not large enough to quote
a failure rate for another team's system.

## 7. The oracle is not independent

`harness/oracle.py` and the pipelines were written by the same person, on the
same day. The oracle is separate code with hand-written ground truth, which
prevents the specific failure of a gate grading itself, but it is not an audit by
a third party. A reader who wants an audit should write the ground truth for the
cases themselves before running the harness. The corpus format is designed for
exactly that.

## 8. False refusals are measured, not impossible

The harness asserts that no case the oracle calls clean is refused, and today
that holds for all 24. A new case with a legitimate default, or a policy with a
safety marker that appears in ordinary conversation, would produce a false
refusal, and the gate has no way to know it was wrong. A refusal costs a human's
attention; the design accepts that cost deliberately, but it is a cost.
