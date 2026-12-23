"""Offline check: does 'ambiguous' coincide with 'no candidate slots', and what are A4's empty answers?

For each pack: the 2x2 of is_ambiguous x empty candidate_slots; and for every A4-v2 prediction that
is completed with no selected plan, its gold cause, whether the case had zero candidate slots, and
what exact repair says about A4's own intent over the full world (kind 'pool_cap' = feasible there).
"""

from __future__ import annotations

import json
from collections import Counter

import sfcommon
from sfcommon import write_json

import repair
from fusion import logged

PACK_NAMES = ("dev", "test", "real")


def gold_cause(ref, expected_status: str) -> str:
    if ref.is_ambiguous:
        return f"ambiguous_{expected_status}"
    return "no_feasible_plan_in_pool" if ref.ref_best_plan_id is None else "feasible_plan_exists"


def check_pack(pack: str) -> dict:
    inputs, refs, status, _ = sfcommon.load_pack(pack)
    cases = {c.case_id: c for c in inputs}
    raw = json.loads(sfcommon.PACKS[pack][0].read_text(encoding="utf-8"))["cases"]
    detail = {str(c["case_id"]): c.get("phenomenon") or "/".join(
        str(c[k]) for k in ("stratum", "target_trap") if c.get(k)) for c in raw}
    table = {f"ambiguous={a},empty_slots={e}": 0 for a in (True, False) for e in (True, False)}
    for case in inputs:
        table[f"ambiguous={refs[case.case_id].is_ambiguous},empty_slots={not case.candidate_slots}"] += 1
    rows = []
    for case_id, pred in logged("A4", pack).items():
        if pred.status != "completed" or pred.selected_plan_id is not None:
            continue
        case, ref = cases[case_id], refs[case_id]
        result = repair.repair(sfcommon.engine_intent(pred.extracted_intent), case.scenario_clock_iso)
        rows.append({"case_id": case_id, "gold_cause": gold_cause(ref, status[case_id]), "detail": detail[case_id],
                     "zero_candidate_slots": not case.candidate_slots,
                     "intent_candidate_mismatch": pred.intent_candidate_mismatch,
                     "repair_kind": result["kind"], "a4_intent_feasible_in_full_world": result["kind"] == "pool_cap"})
    split = Counter((r["gold_cause"], r["zero_candidate_slots"], r["repair_kind"]) for r in rows)
    return {
        "n_cases": len(inputs), "is_ambiguous_x_empty_candidate_slots": table,
        "ambiguity_equals_empty_slots": all(refs[c.case_id].is_ambiguous == (not c.candidate_slots) for c in inputs),
        "a4_completed_no_plan": len(rows),
        "by_gold_cause": dict(Counter(r["gold_cause"] for r in rows)),
        "by_zero_candidate_slots": dict(Counter(str(r["zero_candidate_slots"]) for r in rows)),
        "by_repair_kind": dict(Counter(r["repair_kind"] for r in rows)),
        "split": [{"gold_cause": g, "zero_candidate_slots": z, "repair_kind": k, "n": n}
                  for (g, z, k), n in sorted(split.items())],
        "cases": rows,
    }


def main() -> None:
    summary = {pack: check_pack(pack) for pack in PACK_NAMES}
    write_json(sfcommon.RESULTS / "leak_check" / "summary.json", summary)
    print(json.dumps({p: {k: v for k, v in s.items() if k != "cases"} for p, s in summary.items()}, indent=1))


if __name__ == "__main__":
    main()
