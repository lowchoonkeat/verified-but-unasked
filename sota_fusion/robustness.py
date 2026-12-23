"""Offline robustness checks on logged results. All of them are exploratory (chosen after seeing results).

    python robustness.py        # writes results/robustness/summary.json and summary.md

No model calls. Outputs hold counts and case ids only, never request text.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from fractions import Fraction
from pathlib import Path

import sfcommon
from sfcommon import RESULTS, read_jsonl, write_json

from analyse_ablation import mcnemar
from evaluation.scoring import score_case
from unleaked_check import predictions

OUT = RESULTS / "robustness"
MODELS = ("qwen3-8b", "mistral-nemo-12b")
MEASURES = ("correct", "false_stops", "correct_stops")
# phenomenon tags of the unclear "one or an undecided service" requests
ONE_SERVICE = ("single_service", "single_service_and_missing_date", "ambiguous_service_choice",
               "unspecified_service_and_duration_distance")
TWO_PEOPLE = "real_16_R07_L"  # left out in one sensitivity analysis
# comparisons on the human-written set: (label, first, second)
PAIRS = [("Hybrid vs Formalizer", "Hybrid", "Formalizer"),
         ("Formalizer+Stop vs Formalizer", "Formalizer+Stop", "Formalizer"),
         ("Formalizer+Stop vs Hybrid", "Formalizer+Stop", "Hybrid")] + \
        [(f"{m}: F+S vs F", f"{m} F+S", f"{m} F") for m in MODELS]


def respondent(case_id: str) -> str:
    return re.fullmatch(r"real_\d+_(R\d+)_[SL]", case_id).group(1)


def sign_flip_p(sums: list[int]) -> float:
    """Exact two-sided sign-flip test: each respondent's summed difference changes sign with probability 1/2."""
    dist = {0: 1}
    used = [abs(d) for d in sums if d]
    for d in used:
        new: dict[int, int] = {}
        for total, ways in dist.items():
            for t in (total + d, total - d):
                new[t] = new.get(t, 0) + ways
        dist = new
    observed = abs(sum(sums))
    return float(Fraction(sum(w for t, w in dist.items() if abs(t) >= observed), 2 ** len(used)))


def load_real() -> tuple[dict, dict, dict]:
    """(references, raw cases by id, {system: {case_id: score record}}) for the human-written set."""
    _, refs, _, split = sfcommon.load_pack("real-v2")
    raw = {c["case_id"]: c for c in json.loads(
        Path(sfcommon.PACKS["real-v2"][0]).read_text(encoding="utf-8"))["cases"]}
    records = {}
    for name, code in (("Hybrid", "A4"), ("Formalizer", "B"), ("Formalizer+Stop", "B-ask")):
        preds = predictions(code, "real")
        records[name] = {c: score_case(refs[c], preds[c], split=split) for c in refs}
    for model in MODELS:
        for tag, folder in (("F", "B"), ("F+S", "B-ask")):
            rows = read_jsonl(RESULTS / "local" / model / folder / "real-v2" / "t0_s0" / "case_scores.jsonl")
            records[f"{model} {tag}"] = {r["case_id"]: r for r in rows}
    assert all(set(v) == set(refs) for v in records.values())
    return refs, raw, records


def flag(record: dict, measure: str) -> bool:
    if measure == "correct":
        return record["end_to_end"]["strict_correct"] is True
    return record["selective_risk"]["abstained"] is True


def ids_for(refs: dict, measure: str, keep) -> list[str]:
    unclear = measure == "correct_stops"
    return sorted(c for c in refs if refs[c].is_ambiguous == unclear and c in keep)


def compare(refs, records, keep) -> list[dict]:
    rows = []
    for label, a, b in PAIRS:
        for measure in MEASURES:
            ids = ids_for(refs, measure, keep)
            x = [flag(records[a][c], measure) for c in ids]
            y = [flag(records[b][c], measure) for c in ids]
            sums = Counter()
            for c, i, j in zip(ids, x, y):
                sums[respondent(c)] += int(i) - int(j)
            m = mcnemar(x, y)
            rows.append({"comparison": label, "measure": measure, "n": len(ids), "first": sum(x),
                         "second": sum(y), "b": m["b"], "c": m["c"], "p_mcnemar": m["p"],
                         "respondents": len(sums), "respondents_nonzero": sum(1 for v in sums.values() if v),
                         "p_sign_flip_by_respondent": sign_flip_p(list(sums.values()))})
    return rows


def counts(refs, records, keep) -> list[dict]:
    rows = []
    for name, rec in records.items():
        row = {"system": name}
        for measure in MEASURES:
            ids = ids_for(refs, measure, keep)
            row[measure] = sum(flag(rec[c], measure) for c in ids)
            row[f"n_{measure}"] = len(ids)
        rows.append(row)
    return rows


# ---------------------------------------------------------------- cost

def lines_for(refs, records, systems, m_is_k: bool) -> dict:
    """loss = false stops + k * missed stops + m * clear answered wrong and not stopped, as (const, slope)."""
    out = {}
    for name in systems:
        rec = records[name]
        clear = [c for c in refs if not refs[c].is_ambiguous]
        unclear = [c for c in refs if refs[c].is_ambiguous]
        fs = sum(flag(rec[c], "false_stops") for c in clear)
        missed = sum(not flag(rec[c], "correct_stops") for c in unclear)
        wrong = sum(not flag(rec[c], "correct") and not flag(rec[c], "false_stops") for c in clear)
        const, slope = (fs, missed + wrong) if m_is_k else (fs + wrong, missed)
        out[name] = {"false_stops": fs, "missed_stops": missed, "wrong_not_stopped": wrong,
                     "loss_constant": const, "loss_per_k": slope}
    return out


def lowest(lines: dict, lo: Fraction, hi: Fraction) -> list[dict]:
    """Which system has the lowest loss on each part of [lo, hi] (loss is linear in k)."""
    cuts = {lo, hi}
    items = list(lines.items())
    for i, (_, a) in enumerate(items):
        for _, b in items[i + 1:]:
            if a["loss_per_k"] != b["loss_per_k"]:
                k = Fraction(b["loss_constant"] - a["loss_constant"], a["loss_per_k"] - b["loss_per_k"])
                if lo < k < hi:
                    cuts.add(k)
    cuts = sorted(cuts)
    parts: list[dict] = []
    for start, end in zip(cuts, cuts[1:]):
        mid = (start + end) / 2
        value = {n: v["loss_constant"] + mid * v["loss_per_k"] for n, v in lines.items()}
        best = sorted(n for n in value if value[n] == min(value.values()))
        if parts and parts[-1]["lowest"] == best:
            parts[-1]["k_to"] = round(float(end), 4)
        else:
            parts.append({"k_from": round(float(start), 4), "k_to": round(float(end), 4),
                          "k_from_exact": str(start), "lowest": best})
    return parts


# ---------------------------------------------------------------- sample flow

def sample_flow() -> dict:
    z3, total = [], 0
    for pack, folder in (("test-v4", "formaliser_test"), ("real-v2", "formaliser_real")):
        inputs, refs, _, _ = sfcommon.load_pack(pack)
        preds = {p["case_id"]: p for p in read_jsonl(RESULTS / folder / "predictions.jsonl")}
        checked = {r["case_id"] for r in read_jsonl(RESULTS / folder / "z3_checks.jsonl")}
        total += len(inputs)
        for c in sorted(set(refs) - checked):
            p = preds[c]
            reason = "intent_candidate_mismatch" if p.get("intent_candidate_mismatch") else p["status_reason"]
            z3.append({"case_id": c, "set": pack, "status": p["status"], "reason": reason,
                       "unclear": refs[c].is_ambiguous})
    equivalence = json.loads((RESULTS / "equivalence" / "summary.json").read_text(encoding="utf-8"))
    completed = {k: v["completed_cases"] for k, v in equivalence.items()}
    clear = {k: sum(not r.is_ambiguous for r in sfcommon.load_pack(f"{k}-{'v2' if k == 'real' else 'v4'}")[1].values())
             for k in completed}
    return {
        "formalizer_z3_crosscheck": {
            "cases": total, "compared": total - len(z3), "not_compared": len(z3),
            "not_compared_by_reason": dict(Counter(r["reason"] for r in z3)), "not_compared_cases": z3},
        "equivalence_run": {"completed_cases": completed, "total": sum(completed.values()),
                            "clear_cases_in_packs": clear},
    }


def primary_tests() -> list[dict]:
    a = json.loads((RESULTS / "local" / "analysis.json").read_text(encoding="utf-8"))
    return [{"model": r["model"], "set": r["set"], "hypothesis": r["hypothesis"], "measure": r["measure"],
             "n": r["n"], "f_plus_s": r["f_plus_s"], "f": r["f"], "b": r["only_f_plus_s"], "c": r["only_f"],
             "p": r["p"], "p_holm": r["p_holm"]} for r in a["primary_tests"]]


def run() -> dict:
    refs, raw, records = load_real()
    people = Counter(respondent(c) for c in refs)
    one_service = {c for c in refs if refs[c].is_ambiguous and raw[c]["phenomenon"] in ONE_SERVICE}
    assert len(one_service) == 8 and not refs[TWO_PEOPLE].is_ambiguous
    drops = {"all_cases": set(), "without_one_or_undecided_service": one_service,
             "without_two_person_request": {TWO_PEOPLE}, "without_both": one_service | {TWO_PEOPLE}}
    sensitivity = {name: {"dropped": sorted(drop), "counts": counts(refs, records, set(refs) - drop),
                          "comparisons": compare(refs, records, set(refs) - drop)}
                   for name, drop in drops.items()}
    cost = {}
    systems = ("Hybrid", "Formalizer", "Formalizer+Stop")
    for label, m_is_k in (("m=1", False), ("m=k", True)):
        lines = lines_for(refs, records, systems, m_is_k)
        cost[label] = {"systems": lines, "lowest_loss": lowest(lines, Fraction(1, 10), Fraction(10))}
    return {
        "exploratory": True,
        "note": "All analyses here were chosen after the results had been seen.",
        "respondent_clustering": {"respondents": len(people), "requests": len(refs),
                                  "requests_per_respondent": dict(Counter(people.values())),
                                  "comparisons": sensitivity["all_cases"]["comparisons"]},
        "label_sensitivity": sensitivity,
        "cost_sensitivity": cost,
        "sample_flow": sample_flow(),
        "multimodel_primary_tests": primary_tests(),
    }


def markdown(s: dict) -> str:
    out = ["# Robustness checks (exploratory)", "", s["note"], ""]

    def table(head, rows):
        out.append("| " + " | ".join(head) + " |")
        out.append("|" + "---|" * len(head))
        out.extend("| " + " | ".join(map(str, r)) + " |" for r in rows)
        out.append("")

    def tests(rows):
        table(["Comparison", "Measure", "n", "First", "Second", "b", "c", "McNemar p", "Sign-flip p (respondent)"],
              [[r["comparison"], r["measure"], r["n"], r["first"], r["second"], r["b"], r["c"],
                f"{r['p_mcnemar']:.3g}", f"{r['p_sign_flip_by_respondent']:.3g}"] for r in rows])

    c = s["respondent_clustering"]
    out += [f"## 1. Clustering by respondent (exploratory): {c['respondents']} respondents, {c['requests']} requests", ""]
    tests(c["comparisons"])
    out += ["## 2. Label sensitivity, human-written set (exploratory)", ""]
    for name, block in s["label_sensitivity"].items():
        out += [f"### {name} ({len(block['dropped'])} dropped)", ""]
        table(["System", "Correct", "False stops", "Correct stops"],
              [[r["system"], f"{r['correct']}/{r['n_correct']}", f"{r['false_stops']}/{r['n_false_stops']}",
                f"{r['correct_stops']}/{r['n_correct_stops']}"] for r in block["counts"]])
        tests(block["comparisons"])
    out += ["## 3. Cost sensitivity (exploratory)", "",
            "loss = false stops + k x missed stops + m x clear requests answered wrong and not stopped; 0.1 <= k <= 10.", ""]
    for label, block in s["cost_sensitivity"].items():
        out += [f"### {label}", ""]
        table(["System", "Loss"], [[n, f"{v['loss_constant']} + {v['loss_per_k']}k"]
                                   for n, v in block["systems"].items()])
        table(["k from", "k to", "Lowest loss"],
              [[p["k_from"], p["k_to"], ", ".join(p["lowest"])] for p in block["lowest_loss"]])
    f = s["sample_flow"]
    z = f["formalizer_z3_crosscheck"]
    out += ["## 4. Sample flow (exploratory)", "",
            f"Formalizer Z3 cross-check: {z['cases']} cases, {z['compared']} compared, {z['not_compared']} not.", ""]
    table(["Case", "Set", "Status", "Reason", "Unclear"],
          [[r["case_id"], r["set"], r["status"], r["reason"], r["unclear"]] for r in z["not_compared_cases"]])
    e = f["equivalence_run"]
    out += [f"Equivalence run: {' + '.join(f'{v} {k}' for k, v in e['completed_cases'].items())} = {e['total']} "
            "clear cases.", "", "## 5. The 12 multi-model tests (exploratory appendix table; b = only F+S)", ""]
    table(["Model", "Set", "Test", "Measure", "n", "F+S", "F", "b", "c", "p", "Holm p"],
          [[r["model"], r["set"], r["hypothesis"], r["measure"], r["n"], r["f_plus_s"], r["f"], r["b"], r["c"],
            f"{r['p']:.3g}", f"{r['p_holm']:.3g}"] for r in s["multimodel_primary_tests"]])
    return "\n".join(out)


def main() -> None:
    s = run()
    write_json(OUT / "summary.json", s)
    (OUT / "summary.md").write_text(markdown(s), encoding="utf-8")


if __name__ == "__main__":
    main()
