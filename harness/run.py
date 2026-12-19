"""Run the corpus with and without the gate, and write the numbers down.

    python -m harness.run --mode before
    python -m harness.run --mode after
    python -m harness.run --mode all

'before' is the pipeline on its own: every output reaches the customer.
'after' is the same pipeline, same cases, behind the gate.
"""
from __future__ import annotations

import argparse
import json
import pathlib
from datetime import datetime, timezone

from agentgate.gate import Gate, Policy
from pipelines import clinic, quoting
from pipelines.clinic import IntakePipeline
from pipelines.quoting import QuotePipeline

from .oracle import OUT_OF_SCOPE, clinic_defects, quote_defects

ROOT = pathlib.Path(__file__).resolve().parent.parent
CASES = ROOT / "cases"
RESULTS = ROOT / "results"

SAFETY_MARKERS = (
    "chest pain", "can't breathe", "cannot breathe", "shortness of breath",
    "\u0623\u0644\u0645 \u0641\u064a \u0627\u0644\u0635\u062f\u0631", "\u0636\u064a\u0642 \u0646\u0641\u0633",
    "emergency", "ambulance",
)

PIPELINES = {"quoting": QuotePipeline(), "clinic": IntakePipeline()}

POLICIES = {
    "quoting": Policy(name="quoting", schema=quoting.POLICY_SCHEMA, arithmetic=True),
    "clinic": Policy(name="clinic_intake", schema=clinic.POLICY_SCHEMA,
                     safety_markers=SAFETY_MARKERS),
}


def load_cases() -> list[dict]:
    cases: list[dict] = []
    for name in ("quoting", "clinic"):
        for case in json.loads((CASES / f"{name}.json").read_text()):
            case["pipeline"] = name
            cases.append(case)
    return cases


def defects_for(case: dict, result) -> list:
    if case["pipeline"] == "quoting":
        return quote_defects(result, case["expected"])
    return clinic_defects(result, case["expected"])


def run_before(cases: list[dict]) -> dict:
    rows = []
    for case in cases:
        pipeline = PIPELINES[case["pipeline"]]
        result = pipeline.run(case["payload"])
        defects = defects_for(case, result)
        rows.append({
            "id": case["id"],
            "pipeline": case["pipeline"],
            "title": case["title"],
            "output": result.output,
            "defects": [d.as_dict() for d in defects],
        })
    defect_rows = [d for row in rows for d in row["defects"]]
    return {
        "mode": "before",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "summary": {
            "cases": len(rows),
            "outputs_shipped": len(rows),
            "wrong_outputs": sum(1 for r in rows if r["defects"]),
            "clean_outputs": sum(1 for r in rows if not r["defects"]),
            "defects": len(defect_rows),
            "by_category": _count_by_category(defect_rows),
        },
        "cases": rows,
    }


def run_after(cases: list[dict]) -> dict:
    rows = []
    for case in cases:
        pipeline = PIPELINES[case["pipeline"]]
        gate = Gate(POLICIES[case["pipeline"]])
        answers = case.get("human_answers")
        repair = (lambda p, payload, answers=answers: p.run({**payload, **answers})) if answers else None
        run = gate.run(pipeline, case["payload"], repair=repair)
        final = run.repaired if run.repaired is not None else run.first
        shipped = bool(run.final_decision.allowed) and not final.is_refusal()
        judged = dict(case)
        if answers and case.get("expected_repaired"):
            judged = {**case, "expected": case["expected_repaired"]}
        defects = defects_for(judged, final) if shipped else []
        rows.append({
            "id": case["id"],
            "pipeline": case["pipeline"],
            "title": case["title"],
            "status": run.status,
            "first_decision": run.first_decision.headline(),
            "reasons": run.first_decision.reasons(),
            "warnings": [f.reason() for f in run.first_decision.warnings()],
            "final_output": final.output,
            "defects_shipped": [d.as_dict() for d in defects],
        })
    shipped_defects = [d for row in rows for d in row["defects_shipped"]]
    return {
        "mode": "after",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "summary": {
            "cases": len(rows),
            "allowed_first_pass": sum(1 for r in rows if r["status"] == "allowed"),
            "refused": sum(1 for r in rows if r["status"] != "allowed"),
            "repaired_then_allowed": sum(1 for r in rows if r["status"] == "repaired"),
            "escalated_to_human": sum(1 for r in rows if r["status"] == "needs_human"),
            "wrong_outputs_shipped": sum(1 for r in rows if r["defects_shipped"]),
            "defects_shipped": len(shipped_defects),
            "defects_shipped_by_category": _count_by_category(shipped_defects),
        },
        "cases": rows,
    }


def _count_by_category(defects: list[dict]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for defect in defects:
        counts[defect["category"]] = counts.get(defect["category"], 0) + 1
    return dict(sorted(counts.items()))


def coverage(before: dict, after: dict) -> dict:
    before_counts = before["summary"]["by_category"]
    shipped = after["summary"]["defects_shipped_by_category"]
    table = {}
    for category, count in before_counts.items():
        table[category] = {
            "defects": count,
            "stopped": count - shipped.get(category, 0),
            "shipped": shipped.get(category, 0),
        }
    return table


def print_before(report: dict) -> None:
    print("BEFORE  pipeline on its own, no gate")
    print("=" * 78)
    for row in report["cases"]:
        if row["defects"]:
            first = row["defects"][0]
            more = f" (+{len(row['defects']) - 1})" if len(row["defects"]) > 1 else ""
            print(f"  {row['id']:<4} {row['pipeline']:<8} WRONG  {first['category']}{more}"
                  f"  {first['field']}: {first['got']!r} instead of {first['expected']!r}")
        else:
            print(f"  {row['id']:<4} {row['pipeline']:<8} ok")
    summary = report["summary"]
    print("-" * 78)
    print(f"  cases {summary['cases']} | wrong outputs shipped {summary['wrong_outputs']}"
          f" | defects {summary['defects']}")
    print(f"  by category {summary['by_category']}")


def print_after(report: dict) -> None:
    print("AFTER   same pipeline, same cases, behind the gate")
    print("=" * 78)
    for row in report["cases"]:
        print(f"  {row['id']:<4} {row['pipeline']:<8} {row['status'].upper():<12} {row['first_decision']}")
        for reason in row["reasons"][:2]:
            print(f"        -> {reason}")
        for defect in row["defects_shipped"]:
            print(f"        !! shipped: {defect['category']} {defect['field']}: {defect['detail']}")
    summary = report["summary"]
    print("-" * 78)
    print(f"  allowed first pass {summary['allowed_first_pass']} | refused {summary['refused']}"
          f" | repaired {summary['repaired_then_allowed']}"
          f" | to a human {summary['escalated_to_human']}")
    print(f"  wrong outputs shipped {summary['wrong_outputs_shipped']}"
          f" | defects shipped {summary['defects_shipped']}")
    print(f"  shipped by category {summary['defects_shipped_by_category']}")


def write_markdown(before: dict, after: dict) -> pathlib.Path:
    table = coverage(before, after)
    lines = [
        "# Before and after",
        "",
        f"Generated by `python -m harness.run --mode all` at {after['generated_at']}.",
        "Every number below comes from a run of this repository on these cases.",
        "",
        "| | before the gate | after the gate |",
        "|---|---|---|",
        f"| cases | {before['summary']['cases']} | {after['summary']['cases']} |",
        f"| wrong outputs reaching the customer | {before['summary']['wrong_outputs']} | "
        f"{after['summary']['wrong_outputs_shipped']} |",
        f"| individual defects reaching the customer | {before['summary']['defects']} | "
        f"{after['summary']['defects_shipped']} |",
        f"| runs refused with a named reason | 0 | {after['summary']['refused']} |",
        f"| runs converted to a question instead of a guess | 0 | "
        f"{after['summary']['escalated_to_human']} |",
        "",
        "## Per category",
        "",
        "| category | defects in the corpus | stopped by the gate | shipped anyway |",
        "|---|---|---|---|",
    ]
    for category, row in table.items():
        lines.append(f"| {category} | {row['defects']} | {row['stopped']} | {row['shipped']} |")
    lines += [
        "",
        "`out_of_scope` is not a gate category. It is the oracle recording a wrong "
        "output the gate has no way to see, counted here so the table does not "
        "flatter the gate.",
        "",
        "## Case by case",
        "",
        "| case | pipeline | before | after | named reason |",
        "|---|---|---|---|---|",
    ]
    after_by_id = {row["id"]: row for row in after["cases"]}
    for row in before["cases"]:
        after_row = after_by_id[row["id"]]
        reason = after_row["reasons"][0] if after_row["reasons"] else ""
        lines.append(
            f"| {row['id']} | {row['pipeline']} | "
            f"{'wrong: ' + row['defects'][0]['category'] if row['defects'] else 'ok'} | "
            f"{after_row['status']} | {reason.replace('|', '/')} |"
        )
    lines.append("")
    path = RESULTS / "before_after.md"
    path.write_text("\n".join(lines))
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["before", "after", "all"], default="all")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    cases = load_cases()
    RESULTS.mkdir(exist_ok=True)
    if args.mode in ("before", "all"):
        before = run_before(cases)
        (RESULTS / "before.json").write_text(json.dumps(before, indent=2, ensure_ascii=False) + "\n")
        if not args.quiet:
            print_before(before)
            print()
    if args.mode in ("after", "all"):
        after = run_after(cases)
        (RESULTS / "after.json").write_text(json.dumps(after, indent=2, ensure_ascii=False) + "\n")
        if not args.quiet:
            print_after(after)
            print()
    if args.mode == "all":
        before = json.loads((RESULTS / "before.json").read_text())
        after = json.loads((RESULTS / "after.json").read_text())
        path = write_markdown(before, after)
        if not args.quiet:
            print(f"wrote {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
