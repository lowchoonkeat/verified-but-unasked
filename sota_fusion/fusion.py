"""Offline gated fusion of the logged A4-v2 predictions with the logged B (formaliser) predictions.

No model calls. Exactly two rules, both fixed, both reported:
  gate  : if A4's status is not 'completed', keep A4's prediction; otherwise use B's prediction.
  agree : complete only if both completed and their intents are equal under the repo's normalised
          view (evaluation.scoring._intent_view), then use B's prediction; otherwise
          clarification (A4's own prediction is kept when A4 had already stopped).

    python fusion.py                 # dev and real
    python fusion.py --packs test    # only once formaliser_test is complete
"""

from __future__ import annotations

import argparse
import sys

import sfcommon
from sfcommon import write_json, write_jsonl

from evaluation.runner import load_predictions
from evaluation.scoring import ConditionPrediction, _intent_view, aggregate_stratum, compare_pair, score_case

PACK_NAMES = ("dev", "test", "real")


class IncompletePredictions(RuntimeError):
    pass


def gate(a4: ConditionPrediction, b: ConditionPrediction) -> ConditionPrediction:
    return b if a4.status == "completed" else a4


def agree(a4: ConditionPrediction, b: ConditionPrediction) -> ConditionPrediction:
    if a4.status != "completed":
        return a4
    if b.status == "completed" and _intent_view(a4.extracted_intent) == _intent_view(b.extracted_intent):
        return b
    return ConditionPrediction(case_id=a4.case_id, condition="agree", config_id="fusion-agree",
                               status="clarification", status_reason="fusion_disagreement",
                               extracted_intent=a4.extracted_intent)


RULES = {"gate": gate, "agree": agree}


def relabel(pred: ConditionPrediction, name: str) -> ConditionPrediction:
    return ConditionPrediction.from_dict({**pred.to_dict(), "condition": name, "config_id": f"fusion-{name}"})


def fuse(rule: str, a4: ConditionPrediction, b: ConditionPrediction) -> ConditionPrediction:
    if a4.case_id != b.case_id:
        raise ValueError(f"case mismatch: {a4.case_id} vs {b.case_id}")
    return relabel(RULES[rule](a4, b), rule)


def load_b(pack: str, case_ids: list[str]) -> dict[str, ConditionPrediction]:
    path = sfcommon.RESULTS / f"formaliser_{pack}" / "predictions.jsonl"
    preds = load_predictions(path) if path.exists() else []
    by_id = {p.case_id: p for p in preds}
    missing = [c for c in case_ids if c not in by_id]
    if missing:
        raise IncompletePredictions(
            f"REFUSED: B predictions for the {pack} pack are partial ({len(case_ids) - len(missing)}/{len(case_ids)}"
            f" cases in {path}). Finish 'run.py formaliser --pack {pack}' first. Nothing was written.")
    return by_id


def logged(cond: str, pack: str) -> dict[str, ConditionPrediction]:
    path = sfcommon.CODE / "results" / sfcommon.LOGGED[cond][pack] / "predictions.jsonl"
    return {p.case_id: p for p in load_predictions(path) if p.condition == cond}


def describe(records) -> dict:
    agg = aggregate_stratum(records)
    fidelity = agg["subtask_fidelity"]
    return {
        "n": agg["denominators"]["n_total"], "completed": agg["denominators"]["n_completed"],
        "correct": agg["outcome_counts"]["correct"], "outcome_counts": agg["outcome_counts"],
        "solving_rate": agg["end_to_end"]["solving_rate"],
        "false_abstention_rate": agg["selective_risk"]["false_abstention_rate"],
        "safe_abstention_rate": agg["selective_risk"]["safe_abstention_rate"],
        "false_abstentions": sum(r["selective_risk"]["false_abstention"] is True for r in records),
        "safe_abstentions": sum(r["selective_risk"]["safe_abstention"] is True for r in records),
        "selective_accuracy": agg["selective_risk"]["selective_accuracy"],
        "intent_exact_match_rate": fidelity["intent_exact_match_rate"] if fidelity else None,
    }


def run_pack(pack: str) -> tuple[dict, list[dict]]:
    inputs, refs, _, split = sfcommon.load_pack(pack)
    ids = [c.case_id for c in inputs]
    b = load_b(pack, ids)
    preds = {"A2": logged("A2", pack), "A4": logged("A4", pack), "B": b}
    for rule in RULES:
        preds[rule] = {i: fuse(rule, preds["A4"][i], b[i]) for i in ids}
    records = {name: [score_case(refs[i], p[i], split=split) for i in ids] for name, p in preds.items()}
    groups = {"all": lambda r: True, "clear": lambda r: not r["strata"]["is_ambiguous"],
              "ambiguous": lambda r: r["strata"]["is_ambiguous"]}
    summary = {
        "n_cases": len(ids), "n_clear": sum(not refs[i].is_ambiguous for i in ids),
        "n_ambiguous": sum(refs[i].is_ambiguous for i in ids),
        "conditions": {name: {g: describe([r for r in rs if keep(r)]) for g, keep in groups.items()}
                       for name, rs in records.items()},
        "paired": [compare_pair(rule, other, records[rule], records[other], stratum="all")
                   for rule in RULES for other in ("A4", "B")],
    }
    return summary, [{"pack": pack, **r} for rs in records.values() for r in rs]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--packs", nargs="+", choices=PACK_NAMES, default=["dev", "real"])
    args = ap.parse_args(argv)
    summary, rows = {}, []
    try:
        for pack in args.packs:
            summary[pack], pack_rows = run_pack(pack)
            rows += pack_rows
    except IncompletePredictions as exc:
        print(exc, file=sys.stderr)
        return 1
    out = sfcommon.RESULTS / "fusion"
    write_json(out / "summary.json", summary)
    write_jsonl(out / "case_scores.jsonl", rows)
    for pack, s in summary.items():
        print(f"== {pack}: {s['n_cases']} cases ({s['n_clear']} clear, {s['n_ambiguous']} ambiguous)")
        for name, g in s["conditions"].items():
            a, c, m = g["all"], g["clear"], g["ambiguous"]
            print(f"{name:6} correct {a['correct']} (clear {c['correct']}, ambiguous {m['correct']})  "
                  f"false_abst {c['false_abstentions']}  safe_abst {m['safe_abstentions']}  "
                  f"selective {a['selective_accuracy']:.4f} (clear {c['selective_accuracy']})  "
                  f"intentEM {a['intent_exact_match_rate']:.4f} (clear {c['intent_exact_match_rate']})")
        for p in s["paired"]:
            m = p["binary_metrics"]["solving_rate"]
            print(p["pair"], f"delta {m['delta_a_minus_b']:+.4f} CI {m['ci_95']} {m['ci_method']} "
                             f"p {m['mcnemar_exact_p']:.4f} {m['mcnemar_table']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
