"""The analyses of MULTIMODEL_PLAN.md, from results/local/. Missing or incomplete runs are 'missing'.

    python analyse_local.py        # writes results/local/analysis.json and analysis.md

Holm is applied with m = 12 (the planned family) even when some tests are missing.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

import sfcommon
from sfcommon import read_jsonl, write_json

from evaluation.scoring import _mcnemar_and_ci

LOCAL_RESULTS = sfcommon.RESULTS / "local"
MODELS = ("qwen3-8b", "mistral-nemo-12b")
SETS = ("test-v4", "real-v2")
SIZES = {"test-v4": (164, 36), "real-v2": (30, 25)}  # clear, unclear
SEEDS = (1, 2, 3, 4, 5)
ALPHA = 0.05
FAMILY = 12
# id -> (measure, is the case unclear?, direction of B-ask relative to B)
HYPOTHESES = {
    "H1": ("correct_stops", True, +1),
    "H2": ("false_stops", False, +1),
    "H3": ("correct", False, -1),
}


def flag(record: dict, measure: str) -> bool:
    if measure == "correct_stops":
        return record["selective_risk"]["safe_abstention"] is True
    if measure == "false_stops":
        return record["selective_risk"]["false_abstention"] is True
    return record["end_to_end"]["strict_correct"] is True


def holm(pvalues: list[float | None], m: int = FAMILY) -> list[float | None]:
    """Holm step-down adjusted p-values over a family of m tests; None stays None."""
    order = sorted((p, i) for i, p in enumerate(pvalues) if p is not None)
    adjusted: list[float | None] = [None] * len(pvalues)
    running = 0.0
    for rank, (p, i) in enumerate(order):
        running = max(running, min(1.0, (m - rank) * p))
        adjusted[i] = running
    return adjusted


def verdict(h1: dict, h2: dict) -> str:
    """Per model and set, from H1 and H2 only."""
    if "missing" in (h1.get("status"), h2.get("status")):
        return "missing"
    if h1["direction_as_stated"] and h2["direction_as_stated"]:
        both = all(h["p_holm"] is not None and h["p_holm"] < ALPHA for h in (h1, h2))
        return "replicated" if both else "same direction"
    return "not replicated"


def load_run(root: Path, model: str, condition: str, pack: str, run: str) -> dict[str, dict] | None:
    """case_id -> score record of a complete run, else None."""
    folder = root / model / condition / pack / run
    if not (folder / "summary.json").exists():
        return None
    records = {r["case_id"]: r for r in read_jsonl(folder / "case_scores.jsonl")}
    unclear = sum(r["strata"]["is_ambiguous"] for r in records.values())
    if (len(records) - unclear, unclear) != SIZES[pack]:
        return None
    return records


def primary(root: Path) -> tuple[list[dict], list[dict]]:
    tests = []
    for model in MODELS:
        for pack in SETS:
            f = load_run(root, model, "B", pack, "t0_s0")
            fs = load_run(root, model, "B-ask", pack, "t0_s0")
            for name, (measure, on_unclear, sign) in HYPOTHESES.items():
                row = {"model": model, "set": pack, "hypothesis": name, "measure": measure,
                       "p": None, "p_holm": None}
                if f is None or fs is None:
                    tests.append({**row, "status": "missing"})
                    continue
                if set(f) != set(fs):
                    raise ValueError(f"{model} {pack}: B and B-ask cover different cases")
                ids = [i for i in sorted(f) if f[i]["strata"]["is_ambiguous"] is on_unclear]
                a = np.array([flag(fs[i], measure) for i in ids], dtype=np.int64)
                b = np.array([flag(f[i], measure) for i in ids], dtype=np.int64)
                result = _mcnemar_and_ci(a, b)
                table = result["mcnemar_table"]
                tests.append({**row, "status": "ok", "n": len(ids), "f_plus_s": int(a.sum()), "f": int(b.sum()),
                              "only_f_plus_s": table["a_only"], "only_f": table["b_only"],
                              "p": result["mcnemar_exact_p"],
                              "direction_as_stated": bool((int(a.sum()) - int(b.sum())) * sign > 0)})
    for row, adjusted in zip(tests, holm([t["p"] for t in tests])):
        row["p_holm"] = adjusted
    verdicts = []
    for model in MODELS:
        for pack in SETS:
            h = {t["hypothesis"]: t for t in tests if t["model"] == model and t["set"] == pack}
            verdicts.append({"model": model, "set": pack, "verdict": verdict(h["H1"], h["H2"])})
    return tests, verdicts


def secondary(root: Path) -> list[dict]:
    rows = []
    for model in MODELS:
        for pack in SETS:
            for condition in ("B", "B-ask"):
                runs = {s: load_run(root, model, condition, pack, f"t0.7_s{s}") for s in SEEDS}
                done = [r for r in runs.values() if r is not None]
                row = {"model": model, "set": pack, "condition": condition, "runs": len(done),
                       "missing_seeds": [s for s, r in runs.items() if r is None]}
                for measure, on_unclear, _ in HYPOTHESES.values():
                    counts = [sum(flag(x, measure) for x in r.values()
                                  if x["strata"]["is_ambiguous"] is on_unclear) for r in done]
                    row[measure] = ({"mean": round(sum(counts) / len(counts), 2), "min": min(counts),
                                     "max": max(counts), "values": counts} if counts else "missing")
                rows.append(row)
    return rows


def markdown(tests: list[dict], verdicts: list[dict], seeds: list[dict]) -> str:
    def p(value):
        return "missing" if value is None else f"{value:.4g}"

    lines = ["# Multi-model replication", "", "## Primary: temperature 0, F+S against F",
             "", "| Model | Set | H | F+S | F | Only F+S | Only F | p | p (Holm, m=12) | Direction |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for t in tests:
        if t["status"] == "missing":
            lines.append(f"| {t['model']} | {t['set']} | {t['hypothesis']} | missing | | | | | | |")
            continue
        lines.append(f"| {t['model']} | {t['set']} | {t['hypothesis']} | {t['f_plus_s']}/{t['n']} | "
                     f"{t['f']}/{t['n']} | {t['only_f_plus_s']} | {t['only_f']} | {p(t['p'])} | "
                     f"{p(t['p_holm'])} | {'as stated' if t['direction_as_stated'] else 'not as stated'} |")
    lines += ["", "| Model | Set | Verdict |", "|---|---|---|"]
    lines += [f"| {v['model']} | {v['set']} | {v['verdict']} |" for v in verdicts]
    lines += ["", "## Secondary: temperature 0.7, seeds 1 to 5 (mean [min, max])", "",
              "| Model | Set | Condition | Runs | Correct | False stops | Correct stops |",
              "|---|---|---|---|---|---|---|"]
    for r in seeds:
        cells = [("missing" if r[m] == "missing" else f"{r[m]['mean']} [{r[m]['min']}, {r[m]['max']}]")
                 for m in ("correct", "false_stops", "correct_stops")]
        lines.append(f"| {r['model']} | {r['set']} | {r['condition']} | {r['runs']}/5 | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def analyse(root: Path = LOCAL_RESULTS) -> dict:
    tests, verdicts = primary(root)
    seeds = secondary(root)
    out = {"alpha": ALPHA, "holm_family": FAMILY, "primary_tests": tests, "verdicts": verdicts,
           "secondary": seeds}
    write_json(root / "analysis.json", out)
    (root / "analysis.md").write_text(markdown(tests, verdicts, seeds), encoding="utf-8")
    return out


if __name__ == "__main__":
    result = analyse()
    print((LOCAL_RESULTS / "analysis.md").read_text(encoding="utf-8"))
