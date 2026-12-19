"""Regression locks: the committed numbers must be the numbers a fresh run produces."""
import json
import pathlib

from harness.run import coverage, load_cases, run_after, run_before

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_corpus_is_complete():
    cases = load_cases()
    assert len(cases) == 24
    assert {case["pipeline"] for case in cases} == {"quoting", "clinic"}


def test_before_numbers_match_the_committed_run():
    committed = json.loads((ROOT / "results" / "before.json").read_text())["summary"]
    fresh = run_before(load_cases())["summary"]
    assert fresh == committed


def test_after_numbers_match_the_committed_run():
    committed = json.loads((ROOT / "results" / "after.json").read_text())["summary"]
    fresh = run_after(load_cases())["summary"]
    assert fresh == committed


def test_gate_never_refuses_an_output_the_oracle_calls_clean():
    before = run_before(load_cases())
    after = {row["id"]: row for row in run_after(load_cases())["cases"]}
    for row in before["cases"]:
        if not row["defects"]:
            assert after[row["id"]]["status"] == "allowed", row["id"]


def test_coverage_table_adds_up():
    before = run_before(load_cases())
    after = run_after(load_cases())
    for category, row in coverage(before, after).items():
        assert row["stopped"] + row["shipped"] == row["defects"]
