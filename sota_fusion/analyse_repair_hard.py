"""Tables and the four primary tests of REPAIR_HARD_PLAN.md.

    python analyse_repair_hard.py

Reads results/repair_hard/cases.json and <model>/<mode>/records.jsonl (the dev trial is never
read). Cells that are not complete are written as "missing"; a test needs all 60 pairs, and the
Holm correction needs all 4 tests.
"""

from __future__ import annotations

import json
import math
import statistics
from pathlib import Path

from sfcommon import RESULTS, read_jsonl, write_json

OUT = RESULTS / "repair_hard"
MODELS = ("qwen3-8b", "mistral-nemo-12b")
MODES = ("reasons", "noreason")
OUTCOMES = (("R1", "success"), ("R2", "solved_minimum"))
ALPHA = 0.05


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p-value from the two discordant counts."""
    n = b + c
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(math.comb(n, k) for k in range(min(b, c) + 1)) / 2 ** n)


def holm(p_values: list[float]) -> list[float]:
    order = sorted(range(len(p_values)), key=lambda i: p_values[i])
    out, running = [0.0] * len(p_values), 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(p_values) - rank) * p_values[i]))
        out[i] = running
    return out


def summarise(rows: list[dict]) -> dict:
    solved = [r for r in rows if r["success"]]
    return {"n": len(rows), "solved": len(solved), "solved_minimum": sum(r["solved_minimum"] for r in rows),
            "mean_excess_cost": round(statistics.mean(r["excess_cost"] for r in solved), 4) if solved else None,
            "mean_proposals": round(statistics.mean(r["iterations"] for r in solved), 4) if solved else None}


def analyse(cases: list[dict], records: dict) -> dict:
    """records: {(model, mode): [record, ...]}."""
    by_group = {g: [c["case_id"] for c in cases if c["group"] == g] for g in (1, 2, 3)}
    table = [{"model": "exact (reference)", "mode": "exact", "group": g, "n": len(ids), "solved": len(ids),
              "solved_minimum": len(ids), "mean_excess_cost": 0.0, "mean_proposals": None}
             for g, ids in by_group.items()]
    found = {}
    for model in MODELS:
        for mode in MODES:
            rows = {r["case_id"]: r for r in records.get((model, mode), [])}
            found[model, mode] = rows
            for g, ids in by_group.items():
                have = [rows[i] for i in ids if i in rows]
                cell = summarise(have) if len(have) == len(ids) else {"status": "missing", "have": len(have)}
                table.append({"model": model, "mode": mode, "group": g, **cell})
    new_ids = by_group[2] + by_group[3]
    tests = []
    for model in MODELS:
        a, b_ = found[model, "reasons"], found[model, "noreason"]
        for name, key in OUTCOMES:
            test = {"model": model, "test": name, "outcome": key}
            if all(i in a and i in b_ for i in new_ids):
                pairs = [(bool(a[i][key]), bool(b_[i][key])) for i in new_ids]
                b = sum(x and not y for x, y in pairs)
                c = sum(y and not x for x, y in pairs)
                test.update(n=len(pairs), reasons=sum(x for x, _ in pairs), noreason=sum(y for _, y in pairs),
                            b=b, c=c, p=mcnemar_exact(b, c))
            else:
                test["status"] = "missing"
            tests.append(test)
    complete = all("p" in t for t in tests)
    for test, adjusted in zip(tests, holm([t["p"] for t in tests]) if complete else [None] * len(tests)):
        if "p" in test:
            test["holm_p"] = adjusted if complete else "missing"
            test["significant"] = adjusted < ALPHA if complete else "missing"
    return {"table": table, "primary_tests": tests}


def markdown(result: dict) -> str:
    def cell(row, key):
        if row.get("status") == "missing":
            return "missing"
        value = row.get(key)
        return "n/a" if value is None else (f"{value:.3g}" if isinstance(value, float) else str(value))

    lines = ["# Repair when one change is not enough", "", "Solved and minimum are counts of n cases; excess cost and "
             "proposals are means over solved cases.", "",
             "| Model | Mode | Changes | n | Solved | Minimum | Excess cost | Proposals |", "|---|---|---|---|---|---|---|---|"]
    for r in result["table"]:
        lines.append(f"| {r['model']} | {r['mode']} | {r['group']} | " + " | ".join(
            cell(r, k) for k in ("n", "solved", "solved_minimum", "mean_excess_cost", "mean_proposals")) + " |")
    lines += ["", "## Primary tests (60 new cases, reasons against no reasons, exact McNemar, Holm over 4)", "",
              "| Model | Test | Reasons | No reasons | b | c | p | Holm p |", "|---|---|---|---|---|---|---|---|"]
    for t in result["primary_tests"]:
        if t.get("status") == "missing":
            lines.append(f"| {t['model']} | {t['test']} |" + " missing |" * 6)
        else:
            adjusted = t["holm_p"] if isinstance(t["holm_p"], str) else f"{t['holm_p']:.3g}"
            lines.append(f"| {t['model']} | {t['test']} | {t['reasons']} | {t['noreason']} | {t['b']} | {t['c']} | "
                         f"{t['p']:.3g} | {adjusted} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    cases = json.loads((OUT / "cases.json").read_text(encoding="utf-8"))
    records = {}
    for m in MODELS:
        for d in MODES:
            rows = [r for p in sorted((OUT / m / d).glob("**/records.jsonl")) for r in read_jsonl(p)]
            if len({r["case_id"] for r in rows}) != len(rows):
                raise SystemExit(f"{m} {d}: a case was recorded twice")
            records[m, d] = rows
    result = analyse(cases, records)
    write_json(OUT / "analysis.json", result)
    (OUT / "analysis.md").write_text(markdown(result), encoding="utf-8")
    print(markdown(result))


if __name__ == "__main__":
    main()
