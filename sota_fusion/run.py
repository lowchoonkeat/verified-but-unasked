"""Experiment runner: equivalence | repair | e2e | formaliser. Outputs go to results/<name>/."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import statistics
import sys
import time
from collections import Counter

import sfcommon
from sfcommon import RESULTS, append_jsonl, read_jsonl, write_json, write_jsonl

import repair
import smt_core
from engine.scheduler import classify_plan, schedule_plans
from engine.snapshot import bind_candidates
from evaluation.runner import GeminiQuotaExhausted, load_predictions
from evaluation.scoring import aggregate_stratum, compare_pair, score_case

PACK_NAMES = ("dev", "test", "real")


# ---------------------------------------------------------------- equivalence

def cmd_equivalence(args) -> None:
    out = RESULTS / "equivalence"
    rows, summary = [], {}
    for pack in args.packs:
        rng = random.Random(42)
        pack_rows = []
        for case, ref in sfcommon.completed_cases(pack):
            intent = sfcommon.engine_intent(ref.canonical_intent)
            t0 = time.perf_counter()
            bound = bind_candidates(intent, case.candidate_slots, case.shop_catalogue)
            if bound is None:
                pack_rows.append({"pack": pack, "case_id": case.case_id, "binding_failed": True})
                continue
            sched = schedule_plans(bound, intent, case.travel_matrix)
            t1 = time.perf_counter()
            pool = smt_core.build_pool(intent, case.candidate_slots, case.shop_catalogue)
            solver = smt_core.SmtCase(intent, pool, case.travel_matrix)
            sat, plan, _ = solver.check()
            t2 = time.perf_counter()
            plan_ok = None
            if sat:
                plan_ok = repair.classify(intent, plan, case.travel_matrix)[1]

            # individual plans from the unfiltered case pool: Z3 label vs engine label
            sample_n = mismatch = 0
            if not solver.empty:
                by_id = {a["slot_id"]: a for items in pool.values() for a in items}
                feasible = [p.plan_id for p in sched.ranked_feasible]
                every = sorted(ref.plan_violations)
                picked = set(rng.sample(every, min(args.sample, len(every)))) | set(
                    rng.sample(feasible, min(5, len(feasible))))
                for pid in sorted(picked):
                    slots = [by_id[s] for s in pid.split("|") if s in by_id]
                    if len(slots) != len(pool):
                        continue
                    engine_ok = repair.classify(intent, slots, case.travel_matrix)[1]
                    sample_n += 1
                    mismatch += solver.plan_feasible(slots) != engine_ok
            # gold labels cover plans before window filtering and carry the 4 codes only
            gold_mismatch = sum(
                frozenset(codes) != ref.plan_violations.get(pid, frozenset())
                for pid, codes in ((pid, ev.violations) for pid, ev in sched.evaluations.items()))
            pack_rows.append({
                "pack": pack, "case_id": case.case_id, "binding_failed": False,
                "engine_sat": sched.selected_plan_id is not None, "z3_sat": sat, "z3_plan_engine_feasible": plan_ok,
                "gold_sat": ref.ref_best_plan_id is not None, "n_plans": len(sched.evaluations),
                "sampled_plans": sample_n, "sample_label_mismatches": mismatch,
                "engine_vs_gold_label_mismatches": gold_mismatch,
                "engine_seconds": t1 - t0, "z3_seconds": t2 - t1})
        rows += pack_rows
        ok = [r for r in pack_rows if not r["binding_failed"]]
        summary[pack] = {
            "completed_cases": len(pack_rows), "binding_failed": len(pack_rows) - len(ok),
            "sat_agree": sum(r["engine_sat"] == r["z3_sat"] for r in ok),
            "sat_disagree": [r["case_id"] for r in ok if r["engine_sat"] != r["z3_sat"]],
            "engine_unsat_cases": sum(not r["engine_sat"] for r in ok),
            "engine_sat_vs_gold_sat_disagree": [r["case_id"] for r in ok if r["engine_sat"] != r["gold_sat"]],
            "z3_plans_returned": sum(r["z3_sat"] for r in ok),
            "z3_plans_engine_feasible": sum(r["z3_plan_engine_feasible"] is True for r in ok),
            "sampled_plans": sum(r["sampled_plans"] for r in ok),
            "sample_label_mismatches": sum(r["sample_label_mismatches"] for r in ok),
            "engine_vs_gold_label_mismatches": sum(r["engine_vs_gold_label_mismatches"] for r in ok),
            "engine_seconds_total": round(sum(r["engine_seconds"] for r in ok), 3),
            "engine_seconds_median": round(statistics.median(r["engine_seconds"] for r in ok), 5),
            "engine_seconds_max": round(max(r["engine_seconds"] for r in ok), 5),
            "z3_seconds_total": round(sum(r["z3_seconds"] for r in ok), 3),
            "z3_seconds_median": round(statistics.median(r["z3_seconds"] for r in ok), 5),
            "z3_seconds_max": round(max(r["z3_seconds"] for r in ok), 5),
        }
    write_jsonl(out / "cases.jsonl", rows)
    write_json(out / "summary.json", summary)
    print(json.dumps(summary, indent=2))


# ---------------------------------------------------------------- repair

def infeasible_cases(pack):
    return [(c, r) for c, r in sfcommon.completed_cases(pack) if r.ref_best_plan_id is None]


def users_for(intent, clock):
    """agree-all, and a user who pins what the best agree-all deterministic repair changes."""
    agree = repair.repair(intent, clock)
    pins = agree["best"]["changed"] if agree["best"] else []
    return agree, [("agree_all", []), ("pinned", pins)]


def cmd_repair(args) -> None:
    out = RESULTS / f"repair_{args.mode}"
    path = out / "records.jsonl"
    done = {(r["pack"], r["case_id"], r["user"]): r for r in read_jsonl(path)}
    if args.mode == "det":
        done = {}
        path.unlink(missing_ok=True)
    client = None
    if args.mode != "det":
        from llm_client import GeminiJSON, ProviderError
        from llm_repair import run_loop

        client = GeminiJSON(out / "calls.jsonl")
    stopped = None
    for pack in args.packs:
        for case, ref in infeasible_cases(pack):
            if stopped:
                break
            intent = sfcommon.engine_intent(ref.canonical_intent)
            clock = case.scenario_clock_iso
            agree, users = users_for(intent, clock)
            for user, pins in users:
                if (pack, case.case_id, user) in done:
                    continue
                exact = agree if not pins else repair.repair(intent, clock, pinned=pins)
                menu = list(exact["menu"].values())
                best = exact["best"]
                rec = {"pack": pack, "case_id": case.case_id, "user": user, "mode": args.mode, "pinned": pins,
                       "exact_kind": exact["kind"], "repairable": exact["kind"] != "unrepairable",
                       "exact_changed": best["changed"] if best else None,
                       "exact_cost": best["cost"] if best else None,
                       "exact_min_cost_any_set": min((m["cost"] for m in menu), default=best["cost"] if best else None)}
                if args.mode == "det":
                    rec.update(success=rec["repairable"], iterations=0, changed=rec["exact_changed"],
                               cost=rec["exact_cost"], exact=exact)
                elif not rec["repairable"] and not args.run_unrepairable:
                    # relaxations only: no proposal can succeed, so no calls are spent
                    rec.update(success=False, iterations=0, llm_calls=0, skipped_unrepairable=True)
                else:
                    try:
                        res = run_loop(case.case_id, intent, clock, client, pinned=pins,
                                       no_reason=args.mode == "llm_noreason")
                    except (GeminiQuotaExhausted, ProviderError) as exc:
                        stopped = f"{type(exc).__name__}: {exc}"
                        break
                    rec.update(res)
                    if res["success"] and best:
                        rec["excess_cost_over_best_repair"] = round(res["cost"] - best["cost"], 9)
                        rec["excess_constraints_over_best_repair"] = len(res["changed"]) - len(best["changed"])
                append_jsonl(path, rec)
    records = [r for r in read_jsonl(path) if r["pack"] in args.packs]
    summary = {"mode": args.mode, "stopped": stopped, "packs": {}}
    for pack in args.packs:
        block = {"infeasible_completed_cases": len(infeasible_cases(pack))}
        for user in ("agree_all", "pinned"):
            rows = [r for r in records if r["pack"] == pack and r["user"] == user]
            ran = [r for r in rows if r["success"]]
            fixes = [r for r in ran if r["exact_kind"] == "repair"]
            item = {
                "records": len(rows), "pool_cap": sum(r["exact_kind"] == "pool_cap" for r in rows),
                "repairable": sum(r["repairable"] for r in rows), "success": len(ran),
                "success_excluding_pool_cap": len(fixes),
                "repairable_excluding_pool_cap": sum(r["exact_kind"] == "repair" for r in rows),
                "constraints_changed_count": dict(Counter(len(r["changed"]) for r in ran)),
                "changed_sets": dict(Counter("+".join(r["changed"]) or "none" for r in ran)),
                "mean_cost_successful": round(statistics.mean(r["cost"] for r in fixes), 4) if fixes else None,
            }
            if args.mode != "det":
                item.update({
                    "skipped_unrepairable": sum(bool(r.get("skipped_unrepairable")) for r in rows),
                    "iterations_successful": [r["iterations"] for r in fixes],
                    "mean_excess_cost_over_best_repair": round(statistics.mean(
                        r["excess_cost_over_best_repair"] for r in fixes), 4) if fixes else None,
                    "same_change_set_as_exact": sum(r["changed"] == r["exact_changed"] for r in fixes),
                    "llm_calls_logical": sum(r.get("llm_calls", 0) for r in rows),
                    "tokens": {k: sum((r.get("tokens") or {}).get(k, 0) for r in rows)
                               for k in ("prompt_tokens", "output_tokens", "thinking_tokens")},
                })
            block[user] = item
        summary["packs"][pack] = block
    if client is not None:
        calls = read_jsonl(out / "calls.jsonl")
        summary["api_calls_journalled_ok"] = sum(c.get("status") == "ok" for c in calls)
    write_json(out / ("summary.json" if set(args.packs) == set(PACK_NAMES) or args.mode != "det"
                      else "summary_partial.json"), summary)
    print(json.dumps(summary, indent=2))
    if stopped:
        sys.exit(2)


# ---------------------------------------------------------------- e2e

def gold_violations(plan, gold, matrix) -> list[str]:
    """Gold constraints a plan breaks, in the tracked names plus the hard ones."""
    bad = []
    if sorted(str(a["service"]).lower() for a in plan) != sorted(s.lower() for s in gold.get("services") or ()):
        bad.append("services")
    day = str(gold.get("date") or "")[:10]
    if any(a["date"] != day for a in plan):
        bad.append("date")
    ev = classify_plan(plan, {**gold, "order": None}, matrix)
    bad += sorted(ev.violations - {"budget", "distance"})
    ws, we = smt_core.window_bounds(gold)
    times = [smt_core.slot_interval(a, day or a["date"]) for a in plan]
    if ws is not None and any(t[0] < ws - 1e-9 for t in times):
        bad.append("time_start")
    if we is not None and any(t[1] > we + 1e-9 for t in times):
        bad.append("time_end")
    chain = sfcommon.clean_order(gold.get("order"), [a["service"] for a in plan]) or []
    at = {str(a["service"]).lower(): t for a, t in zip(plan, times)}
    if any(at[q.lower()][0] < at[p.lower()][1] for p, q in zip(chain, chain[1:])):
        bad.append("order")
    bad += sorted(ev.violations & {"budget", "distance"})
    return bad


def cmd_e2e(args) -> None:
    from server.world import load_world

    world = load_world()
    out = RESULTS / "e2e"
    rows, summary = [], {}
    for pack in args.packs:
        inputs, refs, status, split = sfcommon.load_pack(pack)
        cases = {c.case_id: c for c in inputs}
        pred_path = sfcommon.CODE / "results" / sfcommon.LOGGED["A4"][pack] / "predictions.jsonl"
        digest = hashlib.sha256(pred_path.read_bytes()).hexdigest()
        preds = [p for p in load_predictions(pred_path) if p.condition == "A4"]
        nulls = [p for p in preds if p.status == "completed" and p.selected_plan_id is None]
        mismatch = [p.case_id for p in nulls if p.intent_candidate_mismatch]
        pack_rows = []
        for p in nulls:
            if p.intent_candidate_mismatch:
                continue
            case, ref = cases[p.case_id], refs[p.case_id]
            intent = sfcommon.engine_intent(p.extracted_intent)
            result = repair.repair(intent, case.scenario_clock_iso)
            row = {"pack": pack, "case_id": p.case_id, "gold_status": status[p.case_id],
                   "gold_feasible_in_case_pool": ref.ref_best_plan_id is not None,
                   "predicted_intent": intent, "kind": result["kind"]}
            if result["best"]:
                best = result["best"]
                gold = sfcommon.engine_intent(ref.canonical_intent)
                plan = [world.records[s] for s in best["proposed_plan_id"].split("|")]
                broken = gold_violations(plan, gold, world.travel_matrix) if status[p.case_id] == "completed" else None
                row.update(disclosed_relaxed=best["changed"], proposed_plan_id=best["proposed_plan_id"],
                           certified=best["certified"], requires_confirmation=True,
                           gold_violations=broken,
                           undisclosed_violations=None if broken is None
                           else [b for b in broken if b not in best["changed"]])
            pack_rows.append(row)
        rows += pack_rows

        # the scored numbers: re-score the untouched logged predictions
        records = [score_case(refs[p.case_id], p, split=split) for p in preds if p.case_id in refs]
        agg = aggregate_stratum(records)
        logged = json.loads((pred_path.parent / "summary.json").read_text(encoding="utf-8"))
        logged_rate = logged["conditions"]["A4"]["strata"]["all"]["end_to_end"]["solving_rate"]
        proposals = [r for r in pack_rows if "proposed_plan_id" in r]
        checked = [r for r in proposals if r["undisclosed_violations"] is not None]
        summary[pack] = {
            "a4_completed_with_no_plan": len(nulls), "excluded_intent_candidate_mismatch": len(mismatch),
            "mismatch_case_ids": mismatch, "repair_attempted": len(pack_rows),
            "kinds": dict(Counter(r["kind"] for r in pack_rows)),
            "proposals": len(proposals), "proposals_certified": sum(r["certified"] for r in proposals),
            "proposals_checked_against_gold": len(checked),
            "proposals_with_undisclosed_gold_violation": [
                {"case_id": r["case_id"], "violations": r["undisclosed_violations"]}
                for r in checked if r["undisclosed_violations"]],
            "gold_feasible_but_a4_had_no_plan": [r["case_id"] for r in pack_rows if r["gold_feasible_in_case_pool"]],
            "gold_status_not_completed": [r["case_id"] for r in pack_rows if r["gold_status"] != "completed"],
            "proposals_on_gold_not_completed": [r["case_id"] for r in proposals if r["gold_status"] != "completed"],
            "scored_solving_rate_logged": logged_rate,
            "scored_solving_rate_rescored": agg["end_to_end"]["solving_rate"],
            "scored_numbers_unchanged": logged_rate == agg["end_to_end"]["solving_rate"]
            and digest == hashlib.sha256(pred_path.read_bytes()).hexdigest(),
            "predictions_sha256": digest,
        }
    write_jsonl(out / "cases.jsonl", rows)
    write_json(out / "summary.json", summary)
    print(json.dumps(summary, indent=2))


# ---------------------------------------------------------------- formaliser

def cmd_formaliser(args) -> None:
    from llm_client import GeminiJSON, ProviderError
    from llm_formaliser import FormaliserAdapter

    pack = args.pack
    inputs, refs, _, split = sfcommon.load_pack(pack)
    out = RESULTS / f"formaliser_{pack}"
    pred_path = out / "predictions.jsonl"
    done = {r["case_id"] for r in read_jsonl(pred_path)}
    client = GeminiJSON(out / "calls.jsonl")
    adapter = FormaliserAdapter(client)
    stopped = None
    for case in inputs:
        if case.case_id in done:
            continue
        try:
            pred = adapter.run_case(case)
        except (GeminiQuotaExhausted, ProviderError) as exc:
            stopped = f"{type(exc).__name__}: {exc}"
            break
        append_jsonl(pred_path, pred.to_dict())
        for check in adapter.checks:
            append_jsonl(out / "z3_checks.jsonl", check)
        adapter.checks.clear()
    preds = {"B": load_predictions(pred_path) if pred_path.exists() else []}
    if stopped:
        print(f"STOPPED after {len(preds['B'])}/{len(inputs)} cases: {stopped}\nRerun the same command to resume.")
        sys.exit(2)
    for cond in ("A2", "A4"):
        path = sfcommon.CODE / "results" / sfcommon.LOGGED[cond][pack] / "predictions.jsonl"
        preds[cond] = [p for p in load_predictions(path) if p.condition == cond]
    records = {c: [score_case(refs[p.case_id], p, split=split) for p in ps if p.case_id in refs]
               for c, ps in preds.items()}
    calls = [c for c in read_jsonl(out / "calls.jsonl") if c.get("status") == "ok"]
    checks = read_jsonl(out / "z3_checks.jsonl")
    summary = {
        "pack": pack, "n_cases": len(inputs), "model": calls[0]["model"] if calls else None,
        "config_hash": adapter.config_hash(), "api_calls_ok": len(calls),
        "tokens": {k: sum(c["usage"].get(k) or 0 for c in calls)
                   for k in ("prompt_tokens", "output_tokens", "thinking_tokens")},
        "z3_engine_sat_agree": f"{sum(c['agrees_with_engine'] for c in checks)}/{len(checks)}",
        "sources": {c: sfcommon.LOGGED[c][pack] for c in ("A2", "A4")},
        "conditions": {c: {s: aggregate_stratum(rs if s == "all" else
                                                [r for r in rs if r["strata"]["has_feasible_plan"] == (s == "feasible_exists")])
                           for s in ("all", "feasible_exists", "infeasible")}
                       for c, rs in records.items()},
        "paired": [compare_pair("B", c, records["B"], records[c], stratum="all") for c in ("A4", "A2")],
        "not_correct": {c: [{"case_id": r["case_id"], "outcome": r["outcome"], "reason": r["outcome_reason"]}
                            for r in rs if not r["end_to_end"]["strict_correct"]] for c, rs in records.items()},
    }
    write_jsonl(out / "case_scores.jsonl", [r for rs in records.values() for r in rs])
    write_json(out / "summary.json", summary)
    for c, rs in records.items():
        a = summary["conditions"][c]["all"]
        print(c, json.dumps({"outcomes": a["outcome_counts"], **a["end_to_end"], **a["selective_risk"],
                             "intent_em": a["subtask_fidelity"] and a["subtask_fidelity"]["intent_exact_match_rate"]}))
    for p in summary["paired"]:
        print(p["pair"], json.dumps(p["binary_metrics"]["solving_rate"]))


# ---------------------------------------------------------------- formaliser --variant ask

def cmd_formaliser_ask(args) -> None:
    import numpy as np

    from fusion import describe, load_b, logged
    from llm_client import GeminiJSON, ProviderError
    from llm_formaliser_ask import AskAdapter
    from evaluation.scoring import _mcnemar_and_ci

    pack = args.pack
    inputs, refs, _, split = sfcommon.load_pack(pack)
    ids = [c.case_id for c in inputs]
    b = load_b(pack, ids)  # refuse before spending any call if B is incomplete
    out = RESULTS / f"formaliser_ask_{pack}"
    pred_path = out / "predictions.jsonl"
    done = {r["case_id"] for r in read_jsonl(pred_path)}
    client = GeminiJSON(out / "calls.jsonl")
    adapter = AskAdapter(client)
    stopped = None
    for case in inputs:
        if case.case_id in done:
            continue
        try:
            pred = adapter.run_case(case)
        except (GeminiQuotaExhausted, ProviderError) as exc:
            stopped = f"{type(exc).__name__}: {exc}"
            break
        append_jsonl(pred_path, pred.to_dict())
        for check in adapter.checks:
            append_jsonl(out / "z3_checks.jsonl", check)
        adapter.checks.clear()
    mine = load_predictions(pred_path) if pred_path.exists() else []
    if stopped:
        print(f"STOPPED after {len(mine)}/{len(inputs)} cases: {stopped}\nRerun the same command to resume.")
        sys.exit(2)
    preds = {"B-ask": {p.case_id: p for p in mine}, "A4": logged("A4", pack), "B": b}
    records = {c: [score_case(refs[i], ps[i], split=split) for i in ids] for c, ps in preds.items()}
    clear = [k for k, i in enumerate(ids) if not refs[i].is_ambiguous]
    ambiguous = [k for k, i in enumerate(ids) if refs[i].is_ambiguous]

    def paired(other, keep, value):
        a = np.array([int(value(records["B-ask"][k])) for k in keep], dtype=np.int64)
        o = np.array([int(value(records[other][k])) for k in keep], dtype=np.int64)
        return {"pair": ["B-ask", other], **_mcnemar_and_ci(a, o)}

    calls = [c for c in read_jsonl(out / "calls.jsonl") if c.get("status") == "ok"]
    checks = read_jsonl(out / "z3_checks.jsonl")
    others = ("A4", "B")
    summary = {
        "pack": pack, "variant": "ask", "n_cases": len(ids), "n_clear": len(clear), "n_ambiguous": len(ambiguous),
        "model": calls[0]["model"] if calls else None, "config_hash": adapter.config_hash(),
        "api_calls_ok": len(calls),
        "tokens": {k: sum(c["usage"].get(k) or 0 for c in calls)
                   for k in ("prompt_tokens", "output_tokens", "thinking_tokens")},
        "z3_engine_sat_agree": f"{sum(c['agrees_with_engine'] for c in checks)}/{len(checks)}",
        "sources": {"A4": sfcommon.LOGGED["A4"][pack], "B": f"formaliser_{pack}"},
        "conditions": {c: {"all": describe(rs), "clear": describe([rs[k] for k in clear]),
                           "ambiguous": describe([rs[k] for k in ambiguous])} for c, rs in records.items()},
        "paired": [compare_pair("B-ask", o, records["B-ask"], records[o], stratum="all") for o in others],
        "paired_safe_abstention_ambiguous": [
            paired(o, ambiguous, lambda r: r["selective_risk"]["safe_abstention"] is True) for o in others],
        "paired_correct_clear": [
            paired(o, clear, lambda r: r["end_to_end"]["strict_correct"]) for o in others],
        "paired_false_abstention_clear": [
            paired(o, clear, lambda r: r["selective_risk"]["false_abstention"] is True) for o in others],
        "not_correct": [{"case_id": r["case_id"], "outcome": r["outcome"], "reason": r["outcome_reason"]}
                        for r in records["B-ask"] if not r["end_to_end"]["strict_correct"]],
    }
    write_jsonl(out / "case_scores.jsonl", [r for rs in records.values() for r in rs])
    write_json(out / "summary.json", summary)
    for c, g in summary["conditions"].items():
        print(f"{c:6} correct_clear {g['clear']['correct']}/{len(clear)}  "
              f"false_abstention {g['clear']['false_abstentions']}  "
              f"safe_abstention {g['ambiguous']['safe_abstentions']}/{len(ambiguous)}")
    for p in summary["paired_safe_abstention_ambiguous"]:
        print("safe abstention", p["pair"], p["mcnemar_table"], p["mcnemar_exact_p"])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, func in (("equivalence", cmd_equivalence), ("repair", cmd_repair), ("e2e", cmd_e2e),
                       ("formaliser", cmd_formaliser)):
        p = sub.add_parser(name)
        p.set_defaults(func=func)
        if name == "formaliser":
            p.add_argument("--pack", choices=PACK_NAMES, required=True)
            p.add_argument("--variant", choices=("b", "ask"), default="b")
        else:
            p.add_argument("--packs", nargs="+", choices=PACK_NAMES, default=list(PACK_NAMES))
        if name == "equivalence":
            p.add_argument("--sample", type=int, default=40)
        if name == "repair":
            p.add_argument("--mode", choices=("det", "llm", "llm_noreason"), required=True)
            p.add_argument("--run-unrepairable", action="store_true",
                           help="also call the LLM where exact enumeration shows no repair exists")
    args = ap.parse_args()
    if getattr(args, "variant", None) == "ask":
        args.func = cmd_formaliser_ask
    args.func(args)


if __name__ == "__main__":
    main()
