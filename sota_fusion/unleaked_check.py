"""Offline audit of the unleaked packs (option-a-pack-v4, real-user-pack-v2). No model calls.

structure: clear vs ambiguous on slot features A3I-0 can see, old and new packs (AUC with ambiguous
           as the positive class; best single-threshold balanced accuracy, fitted and scored on the
           same cases, so optimistic).
replay:    the logged A2, A4, B and B-ask predictions re-bound and re-scheduled on the new pools with
           the logged intent kept as is; other statuses kept. The same replay on the old packs must
           reproduce the logged status and selected plan.
"""

from __future__ import annotations

import json
import math
from datetime import datetime

import sfcommon
from sfcommon import write_json

from fusion import logged
from engine.pipeline import _extract_vendor_kl_distances
from engine.scheduler import schedule_plans
from engine.snapshot import bind_candidates
from evaluation.runner import load_predictions
from evaluation.scoring import ConditionPrediction, score_case

PACKS = {"dev": "dev-v4", "test": "test-v4", "real": "real-v2"}  # old name -> new name
SYSTEMS = ("A2", "A4", "B", "B-ask")


# ---------------------------------------------------------------- structure

def features(case: dict) -> dict:
    pools: dict[str, list] = {}
    for slot in case["candidate_slots"]:
        pools.setdefault(slot["service"], []).append(slot)
    starts, ends = [], []
    for s in case["candidate_slots"]:
        midnight = datetime.fromisoformat(s["date"] + "T00:00:00+08:00")
        starts.append((datetime.fromisoformat(s["start"]) - midnight).total_seconds() / 60)
        ends.append((datetime.fromisoformat(s["end"]) - midnight).total_seconds() / 60)
    return {
        "service_pools": len(pools),
        "total_slots": len(case["candidate_slots"]),
        "max_slots_per_pool": max(map(len, pools.values()), default=0),
        "plan_count": math.prod(map(len, pools.values())) if pools else 0,
        "vendor_count": len({s["vendor_id"] for s in case["candidate_slots"]}),
        # minutes from midnight of the slot date; 0 when there are no slots
        "earliest_start_min": min(starts, default=0),
        "latest_end_min": max(ends, default=0),
        "time_span_min": max(ends) - min(starts) if starts else 0,
    }


def auc(pos: list, neg: list) -> float:
    return sum((p > n) + 0.5 * (p == n) for p in pos for n in neg) / (len(pos) * len(neg))


def best_threshold(pos: list, neg: list) -> dict:
    best = {"balanced_accuracy": 0.5, "rule": "constant"}
    for t in sorted(set(pos + neg)):
        for name, hit in ((">=", lambda x: x >= t), ("<=", lambda x: x <= t)):
            score = (sum(map(hit, pos)) / len(pos) + sum(not hit(x) for x in neg) / len(neg)) / 2
            if score > best["balanced_accuracy"]:
                best = {"balanced_accuracy": score, "rule": f"ambiguous if x {name} {t:g}"}
    return best


def structure(name: str) -> dict:
    cases = json.loads(sfcommon.PACKS[name][0].read_text(encoding="utf-8"))["cases"]
    rows = [(c["case_id"], bool(c["is_ambiguous"]), features(c)) for c in cases]
    out = {"n_ambiguous": sum(a for _, a, _ in rows), "n_clear": sum(not a for _, a, _ in rows), "features": {}}
    for key in rows[0][2]:
        pos = [f[key] for _, a, f in rows if a]
        neg = [f[key] for _, a, f in rows if not a]
        out["features"][key] = {"auc": auc(pos, neg), **best_threshold(pos, neg),
                                "ambiguous_mean": sum(pos) / len(pos), "clear_mean": sum(neg) / len(neg)}
    for label, flag in (("ambiguous", True), ("clear", False)):
        single = [cid for cid, a, f in rows if a is flag and f["service_pools"] == 1]
        out[f"single_pool_{label}"] = {"n": len(single), "cases": single}
    return out


# ---------------------------------------------------------------- replay

def replay(case, pred: ConditionPrediction) -> ConditionPrediction:
    """The engine's bind-and-schedule step (as llm_formaliser.plan_case) with the logged intent."""
    if pred.status != "completed":
        return pred
    intent = pred.extracted_intent
    bound = bind_candidates(intent, case.candidate_slots, case.shop_catalogue)
    fields = dict(case_id=pred.case_id, condition=pred.condition, config_id=pred.config_id,
                  status="completed", extracted_intent=intent)
    if bound is None:
        return ConditionPrediction(status_reason="intent_candidate_mismatch", intent_candidate_mismatch=True,
                                   **fields)
    sched = schedule_plans(bound, intent, case.travel_matrix,
                           vendor_kl_distances=_extract_vendor_kl_distances(case.shop_catalogue))
    return ConditionPrediction(selected_plan_id=sched.selected_plan_id,
                               predicted_plan_violations=sched.plan_violations,
                               presented_plan_ids=sched.presented_plan_ids, **fields)


def predictions(system: str, pack: str) -> dict[str, ConditionPrediction]:
    if system in ("A2", "A4"):
        return logged(system, pack)
    folder = f"formaliser_ask_{pack}" if system == "B-ask" else f"formaliser_{pack}"
    return {p.case_id: p for p in load_predictions(sfcommon.RESULTS / folder / "predictions.jsonl")
            if p.condition == system}


def tally(refs, preds: dict, split: str) -> dict:
    records = {cid: score_case(refs[cid], p, split=split) for cid, p in preds.items()}
    ambiguous = [cid for cid in preds if refs[cid].is_ambiguous]
    done = [preds[cid] for cid in ambiguous if preds[cid].status == "completed"]
    mismatch = sum(p.intent_candidate_mismatch for p in done)
    concrete = sum(p.selected_plan_id is not None for p in done)
    return {
        "n": len(preds), "n_clear": len(preds) - len(ambiguous), "n_ambiguous": len(ambiguous),
        "correct": sum(r["outcome"] == "correct" for r in records.values()),
        "false_abstentions": sum(r["selective_risk"]["false_abstention"] is True for r in records.values()),
        "safe_abstentions": sum(r["selective_risk"]["safe_abstention"] is True for r in records.values()),
        "ambiguous_completed": {"concrete_plan": concrete, "no_plan": len(done) - concrete - mismatch,
                                "intent_candidate_mismatch": mismatch},
    }


def replay_pack(system: str, pack: str) -> dict:
    preds = predictions(system, pack)
    old_inputs, old_refs, _, split = sfcommon.load_pack(pack)
    new_inputs, new_refs, _, _ = sfcommon.load_pack(PACKS[pack])
    old_cases = {c.case_id: c for c in old_inputs}
    new_cases = {c.case_id: c for c in new_inputs}
    ids = [cid for cid in old_cases if cid in preds]
    old_replay = {cid: replay(old_cases[cid], preds[cid]) for cid in ids}
    differs = [{"case_id": cid,
                "logged": [preds[cid].status, preds[cid].selected_plan_id],
                "replayed": [old_replay[cid].status, old_replay[cid].selected_plan_id]}
               for cid in ids
               if (old_replay[cid].status, old_replay[cid].selected_plan_id)
               != (preds[cid].status, preds[cid].selected_plan_id)]
    new_replay = {cid: replay(new_cases[cid], preds[cid]) for cid in ids}
    return {
        "n_cases": len(old_cases), "n_predictions": len(ids),
        "old_replay_differs": differs,
        "old_logged": tally(old_refs, {cid: preds[cid] for cid in ids}, split),
        "new_replayed": tally(new_refs, new_replay, split),
    }


def main() -> None:
    summary = {
        "structure": {name: structure(name) for pair in PACKS.items() for name in pair},
        "replay": {system: {pack: replay_pack(system, pack) for pack in PACKS} for system in SYSTEMS},
    }
    write_json(sfcommon.RESULTS / "unleaked_check" / "summary.json", summary)

    for name, s in summary["structure"].items():
        print(f"\n[{name}] ambiguous {s['n_ambiguous']}, clear {s['n_clear']}")
        for key, f in s["features"].items():
            print(f"  {key:20} AUC {f['auc']:.3f}  BA {f['balanced_accuracy']:.3f}  "
                  f"mean amb/clear {f['ambiguous_mean']:.1f}/{f['clear_mean']:.1f}  ({f['rule']})")
        for label in ("ambiguous", "clear"):
            single = s[f"single_pool_{label}"]
            print(f"  single pool, {label}: {single['n']} {single['cases']}")
    print()
    for system, packs in summary["replay"].items():
        for pack, r in packs.items():
            print(f"{system:5} {pack:4} preds {r['n_predictions']}/{r['n_cases']} "
                  f"old-replay differs {len(r['old_replay_differs'])} {r['old_replay_differs'][:5]}")
            for label in ("old_logged", "new_replayed"):
                print(f"      {label:12} {r[label]}")


if __name__ == "__main__":
    main()
