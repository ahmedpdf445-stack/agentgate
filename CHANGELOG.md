# Changelog

## 0.1.0 - 2026-12-19

First release.

- `agentgate`: a contract (claims, ledger, trace), a nine-category failure
  taxonomy, seven checkers, and a gate that allows, repairs or refuses a run with
  a named reason.
- Two reference pipelines with their defects marked in the source: a quoting
  pipeline and a clinic intake pipeline.
- A 24-case corpus with hand-written ground truth and an oracle that does not
  import the gate.
- A before/after harness that writes `results/` and a regression lock on the
  committed numbers.
- 44 tests, a one-command reproduction script, and a demo recorded from a real
  run.
