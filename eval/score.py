"""Regenerate gold_standard.csv's pipeline columns from the run records.

The hand-authored columns -- gold_outcome, gold_citing_lines, gold_quote,
gold_rationale, human_assessment -- are read from the existing CSV and written
back unchanged. Everything else is computed from runs/*.json, so the file
cannot drift from the runs the way a hand-filled column does.

Both stages are reported. `coverage` is the theme agent unaided;
`final_coverage` is after the review pass. A change can improve one and
degrade the other, so neither is reported alone.

    python eval/score.py            # rewrite eval/gold_standard.csv
    python eval/score.py --check    # score only, write nothing
"""

import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = ROOT / "eval" / "gold_standard.csv"
RUNS_DIR = ROOT / "runs"

# Hand-authored. Never computed, never overwritten.
GOLD_COLUMNS = [
    "report",
    "theme",
    "gold_outcome",
    "gold_citing_lines",
    "gold_quote",
    "gold_rationale",
    "human_assessment",
]
COMPUTED_COLUMNS = [
    "outcome_before_review",
    "outcome_after_review",
    "match_before_review",
    "match_after_review",
    "severity",
    "run_file",
    "source_hash",
]

# Ordered, so a disagreement inside it is a degree call rather than a
# different reading of scope.
DEGREE_SCALE = ("not_disclosed", "partially_disclosed", "disclosed")


def severity_of(gold: str, got: str) -> str:
    if got is None or got == "":
        return "no_run"
    if gold == got:
        return "match"
    if gold in DEGREE_SCALE and got in DEGREE_SCALE:
        return "degree_miss"
    return "scope_miss"


def load_runs(runs_dir: Path):
    """(report, theme) -> {before, after, run_file, source_hash}, newest run wins."""
    rows = {}
    for path in sorted(runs_dir.glob("*.json"), key=lambda p: p.stat().st_mtime):
        record = json.loads(path.read_text(encoding="utf-8"))
        report = record.get("report_id")
        before = {c["theme"]: c.get("outcome") for c in record.get("coverage") or []}
        after = {c["theme"]: c.get("outcome") for c in record.get("final_coverage") or []}
        for theme in set(before) | set(after):
            rows[(report, theme)] = {
                "outcome_before_review": before.get(theme, ""),
                # No review pass on this run: the agent's own outcome stands.
                "outcome_after_review": after.get(theme, before.get(theme, "")),
                "run_file": path.name,
                "source_hash": (record.get("hash") or "")[:12],
            }
    return rows


def build(csv_path: Path, runs_dir: Path):
    with csv_path.open(encoding="utf-8-sig", newline="") as fh:
        gold_rows = list(csv.DictReader(fh))
    runs = load_runs(runs_dir)

    out = []
    for row in gold_rows:
        key = (row["report"], row["theme"])
        run = runs.get(key, {})
        gold = row["gold_outcome"]
        before = run.get("outcome_before_review", "")
        after = run.get("outcome_after_review", "")
        out.append(
            {
                **{c: row.get(c, "") for c in GOLD_COLUMNS},
                "outcome_before_review": before,
                "outcome_after_review": after,
                "match_before_review": "yes" if before == gold else "no" if before else "",
                "match_after_review": "yes" if after == gold else "no" if after else "",
                "severity": severity_of(gold, after),
                "run_file": run.get("run_file", ""),
                "source_hash": run.get("source_hash", ""),
            }
        )
    missing = [k for k in (( r["report"], r["theme"]) for r in gold_rows) if k not in runs]
    return out, missing


def report(rows, missing):
    scored = [r for r in rows if r["outcome_after_review"]]
    for label, column in (
        ("before review", "match_before_review"),
        ("after review", "match_after_review"),
    ):
        hits = sum(1 for r in scored if r[column] == "yes")
        pct = round(100 * hits / len(scored), 1) if scored else 0.0
        print(f"  {label:14} {hits}/{len(scored)} = {pct}%")
    for r in rows:
        if r["severity"] not in ("match", "no_run"):
            print(
                f"  miss: {r['report']} {r['theme']} "
                f"gold={r['gold_outcome']} after_review={r['outcome_after_review']} "
                f"({r['severity']})"
            )
    if missing:
        print(f"  no run record for {len(missing)} gold row(s): {missing}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="score only, write nothing")
    args = ap.parse_args()

    rows, missing = build(CSV_PATH, RUNS_DIR)
    print(f"Scored {len(rows)} gold rows against {len(list(RUNS_DIR.glob('*.json')))} run record(s):")
    report(rows, missing)

    if args.check:
        print("\n--check: nothing written.")
        return

    tmp = CSV_PATH.with_suffix(".csv.tmp")
    with tmp.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=GOLD_COLUMNS + COMPUTED_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(CSV_PATH)
    print(f"\nWrote {CSV_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
