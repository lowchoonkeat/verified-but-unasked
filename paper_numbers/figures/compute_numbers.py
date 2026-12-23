"""Recompute every number used in the paper from the logged result files and write numbers.json.

Run with the project environment (read-only use of ROOT/code and ROOT/sota_fusion, no model calls):
    PYTHONDONTWRITEBYTECODE=1 sota_fusion/.venv/Scripts/python.exe paper_ieee_access/figures/compute_numbers.py
The script stops if a recomputed count differs from the recorded summary files or from EXPECTED.
"""
from __future__ import annotations

import json
import math
import sys
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
SF = ROOT / "sota_fusion"
sys.path.insert(0, str(SF))

import sfcommon  # noqa: E402
from engine.scheduler import classify_plan  # noqa: E402
from evaluation.runner import load_predictions  # noqa: E402
from evaluation.scoring import score_case  # noqa: E402
from fusion import logged  # noqa: E402
from unleaked_check import predictions, replay  # noqa: E402

RES = SF / "results"
NEW = {"test": "test-v4", "real": "real-v2"}
NAMES = {"A2": "Grammar", "A4": "Hybrid", "B": "Formalizer", "B-ask": "FormalizerStop"}
SYSTEMS = {"real": ("A2", "A4", "B", "B-ask"), "test": ("A2", "A4", "B", "B-ask")}
EXPECTED = {  # (correct, false stops, correct stops)
    "real": {"A2": (14, 7, 18), "A4": (21, 4, 17), "B": (27, 0, 3), "B-ask": (19, 9, 20)},
    "test": {"A2": (159, 2, 25), "A4": (159, 2, 25), "B": (161, 0, 4), "B-ask": (146, 15, 31)},
}


def rel(path) -> str:
    return str(Path(path).resolve().relative_to(ROOT)).replace("\\", "/")


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def wilson(k: int, n: int, z: float = 1.959963984540054) -> list[float]:
    p = k / n
    d = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(100 * max(0.0, mid - half), 1), round(100 * min(1.0, mid + half), 1)]


def mcnemar(a: list[bool], b: list[bool]) -> dict:
    x = sum(i and not j for i, j in zip(a, b))
    y = sum(j and not i for i, j in zip(a, b))
    n = x + y
    p = 1.0 if n == 0 else min(1.0, 2 * sum(math.comb(n, i) for i in range(min(x, y) + 1)) / 2 ** n)
    return {"a_only": x, "b_only": y, "p": p}


def rate(k, n):
    return {"k": k, "n": n, "pct": round(100 * k / n, 1), "wilson95": wilson(k, n)}


def pred_path(system: str, pack: str) -> str:
    if system in ("A2", "A4"):
        return rel(sfcommon.CODE / "results" / sfcommon.LOGGED[system][pack] / "predictions.jsonl")
    folder = f"formaliser_ask_{pack}" if system == "B-ask" else f"formaliser_{pack}"
    return rel(RES / folder / "predictions.jsonl")


def reading_and_stopping(out: dict) -> None:
    unleaked = load(RES / "unleaked_check" / "summary.json")
    fusion = load(RES / "fusion" / "summary.json")
    for pack, systems in SYSTEMS.items():
        _, refs, _, split = sfcommon.load_pack(pack)
        inputs_new, refs_new, _, _ = sfcommon.load_pack(NEW[pack])
        new_cases = {c.case_id: c for c in inputs_new}
        clear = [c for c in refs if not refs[c].is_ambiguous]
        unclear = [c for c in refs if refs[c].is_ambiguous]
        flags, block = {}, {}
        for s in systems:
            preds = predictions(s, pack)
            assert set(preds) == set(refs), (s, pack)
            rec = {c: score_case(refs[c], preds[c], split=split) for c in refs}
            ok = {c: rec[c]["end_to_end"]["strict_correct"] for c in refs}
            stop = {c: rec[c]["selective_risk"]["abstained"] for c in refs}
            got = (sum(ok[c] for c in clear), sum(stop[c] for c in clear), sum(stop[c] for c in unclear))
            assert got == EXPECTED[pack][s], f"{s} {pack}: recomputed {got} != expected {EXPECTED[pack][s]}"
            assert not any(ok[c] for c in unclear)
            if s == "B-ask" and pack == "test":
                # unleaked_check ran before this run finished; check against the run's own summary
                t = load(RES / "formaliser_ask_test" / "summary.json")["conditions"]["B-ask"]["all"]
                assert (t["correct"], t["false_abstentions"], t["safe_abstentions"]) == got, (s, pack)
                assert t["n"] == len(refs) and t["outcome_counts"]["technical_failure"] == 0
            else:
                tally = unleaked["replay"][s][pack]
                for label in ("old_logged", "new_replayed"):
                    t = tally[label]
                    assert (t["correct"], t["false_abstentions"], t["safe_abstentions"]) == got, (s, pack, label)
            flags[s] = (ok, stop)
            replayed = {c: replay(new_cases[c], preds[c]) for c in refs}
            done = [c for c in unclear if replayed[c].status == "completed"]
            block[NAMES[s]] = {
                "correct": rate(got[0], len(clear)), "false_stop": rate(got[1], len(clear)),
                "correct_stop": rate(got[2], len(unclear)),
                "unclear_completed_v4": {
                    "total": len(done),
                    "returns_plan": sum(replayed[c].selected_plan_id is not None for c in done),
                    "no_feasible_plan": sum(replayed[c].selected_plan_id is None
                                            and not replayed[c].intent_candidate_mismatch for c in done),
                    "services_mismatch": sum(replayed[c].intent_candidate_mismatch for c in done)},
                "unclear_unsupported": sorted(c for c in unclear
                                              if rec[c]["outcome"] == "unsupported_input"),
                "unclear_not_stopped": sorted(c for c in unclear if not stop[c]),
                "clear_false_stops": sorted(c for c in clear if stop[c]),
                "clear_wrong": sorted(c for c in clear if not ok[c]),
                "source": pred_path(s, pack),
            }
        pairs = [("A4", "B"), ("B-ask", "B"), ("B-ask", "A4")]
        block["paired"] = {
            f"{NAMES[a]}_vs_{NAMES[b]}": {
                measure: mcnemar([flags[a][i][c] for c in ids], [flags[b][i][c] for c in ids])
                for measure, i, ids in (("clear_correct", 0, clear), ("false_stop", 1, clear),
                                        ("correct_stop", 1, unclear))}
            for a, b in pairs if a in flags and b in flags}
        block["n_clear"], block["n_unclear"] = len(clear), len(unclear)
        out[pack] = block

    P = out["real"]["paired"]
    assert (P["Hybrid_vs_Formalizer"]["correct_stop"]["a_only"], P["Hybrid_vs_Formalizer"]["correct_stop"]["b_only"]) == (14, 0)
    assert round(P["Hybrid_vs_Formalizer"]["correct_stop"]["p"], 4) == 0.0001
    T = out["test"]["paired"]["Hybrid_vs_Formalizer"]["correct_stop"]
    assert (T["a_only"], T["b_only"]) == (21, 0)
    assert (P["FormalizerStop_vs_Formalizer"]["correct_stop"]["a_only"],
            P["FormalizerStop_vs_Formalizer"]["correct_stop"]["b_only"]) == (17, 0)
    q = P["FormalizerStop_vs_Formalizer"]["clear_correct"]
    assert (q["a_only"], q["b_only"], round(q["p"], 3)) == (0, 8, 0.008)
    q = P["FormalizerStop_vs_Hybrid"]["clear_correct"]
    assert (q["a_only"], q["b_only"], round(q["p"], 2)) == (2, 4, 0.69)
    q = P["FormalizerStop_vs_Hybrid"]["correct_stop"]
    assert (q["a_only"], q["b_only"], round(q["p"], 2)) == (5, 2, 0.45)

    out["combinations"] = {
        pack: {n: {"correct": v["all"]["correct"], "false_stop": v["clear"]["false_abstentions"],
                   "correct_stop": v["ambiguous"]["safe_abstentions"]}
               for n, v in fusion[pack]["conditions"].items() if n in ("gate", "agree")}
        for pack in ("real", "test")}
    out["combinations"]["source"] = rel(RES / "fusion" / "summary.json")


def categories(out: dict) -> None:
    """Composition of the two sets and of the stops, by annotated category (no request text)."""
    real_group = {
        "single_service": "one or an undecided service", "single_service_and_missing_date": "one or an undecided service",
        "ambiguous_service_choice": "one or an undecided service",
        "unspecified_service_and_duration_distance": "one or an undecided service",
        "missing_date": "missing or vague date", "missing_date_and_vague_time": "missing or vague date",
        "missing_date_and_contradictory_venue": "missing or vague date", "underspecified_date": "missing or vague date",
        "underspecified_weekend_and_typo": "missing or vague date",
        "vague_time": "vague time", "vague_time_and_manglish_order": "vague time", "typo_starting": "vague time",
        "per_service_fixed_times": "unsupported", "multi_day_itinerary": "unsupported",
        "recurring_and_per_service_slots": "unsupported", "out_of_horizon_date": "unsupported"}
    for pack in ("test", "real"):
        path = sfcommon.PACKS[NEW[pack]][0]
        raw = load(path)["cases"]
        _, refs, _, _ = sfcommon.load_pack(NEW[pack])

        def cat(c):
            return c["target_trap"] if pack == "test" else real_group[c["phenomenon"]]

        unclear = [c for c in raw if refs[c["case_id"]].is_ambiguous]
        clear = [c for c in raw if not refs[c["case_id"]].is_ambiguous]
        intents = [refs[c["case_id"]].canonical_intent for c in clear]
        info = {
            "unclear_by_category": dict(Counter(cat(c) for c in unclear)),
            "clear_two_services": sum(len(i["services"]) == 2 for i in intents),
            "clear_three_services": sum(len(i["services"]) == 3 for i in intents),
            "clear_no_feasible_plan": sum(refs[c["case_id"]].ref_best_plan_id is None for c in clear),
            "clear_with_time": sum(bool(i.get("time") or i.get("time_window")) for i in intents),
            "clear_with_budget": sum(i.get("budget_rm") is not None for i in intents),
            "clear_with_distance": sum(i.get("distance_km") is not None for i in intents),
            "clear_with_order": sum(bool(i.get("order_edges")) for i in intents),
            "max_plans_in_a_case": max(len(refs[c["case_id"]].plan_violations) for c in clear),
            "source": rel(path),
        }
        if pack == "test":
            info["strata"] = dict(sorted(Counter(c["stratum"] for c in raw).items()))
            info["clear_by_stratum"] = dict(sorted(Counter(c["stratum"] for c in clear).items()))
        by_id = {c["case_id"]: c for c in unclear}
        for name, block in out[pack].items():
            if isinstance(block, dict) and "unclear_not_stopped" in block:
                block["unclear_not_stopped_by_category"] = dict(Counter(cat(by_id[c]) for c in block["unclear_not_stopped"]))
        single = load(RES / "unleaked_check" / "summary.json")["structure"][NEW[pack]]
        info["single_pool_unclear"] = single["single_pool_ambiguous"]["n"]
        info["single_pool_clear"] = single["single_pool_clear"]["n"]
        out[pack]["composition"] = info


def repair(out: dict) -> None:
    res = {}
    for mode, label in (("det", "exact"), ("llm", "llm_reasons"), ("llm_noreason", "llm_no_reasons")):
        path = RES / f"repair_{mode}" / "records.jsonl"
        rows = [r for r in sfcommon.read_jsonl(path) if r["pack"] == "test"]
        summ = load(RES / f"repair_{mode}" / "summary.json")["packs"]["test"]
        for user, ulabel in (("agree_all", "accepting"), ("pinned", "refusing")):
            mine = [r for r in rows if r["user"] == user]
            fix = [r for r in mine if r["repairable"]]
            ok = [r for r in fix if r["success"]]
            assert len(ok) == summ[user]["success"]
            item = {"cases": len(mine), "repairable": len(fix), "solved": len(ok),
                    "one_change": sum(len(r["changed"]) == 1 for r in ok),
                    "changes": dict(sorted(Counter(len(r["changed"]) for r in ok).items())),
                    "source": rel(path)}
            if mode != "det":
                item["same_set"] = sum(r["changed"] == r["exact_changed"] for r in ok)
                item["mean_excess_cost"] = round(sum(r["excess_cost_over_best_repair"] for r in ok) / len(ok), 2)
                item["mean_iterations"] = round(sum(r["iterations"] for r in ok) / len(ok), 1)
                item["max_iterations"] = max(r["iterations"] for r in ok)
                assert item["same_set"] == summ[user]["same_change_set_as_exact"]
            else:
                item["changed_sets"] = summ[user]["changed_sets"]
            res.setdefault(ulabel, {})[label] = item
    a, p = res["accepting"], res["refusing"]
    assert (a["exact"]["solved"], a["exact"]["one_change"]) == (30, 30)
    assert (a["llm_reasons"]["solved"], a["llm_reasons"]["same_set"], a["llm_reasons"]["mean_excess_cost"],
            a["llm_reasons"]["mean_iterations"]) == (30, 23, 0.31, 1.7)
    assert (a["llm_no_reasons"]["solved"], a["llm_no_reasons"]["same_set"], a["llm_no_reasons"]["mean_excess_cost"],
            a["llm_no_reasons"]["mean_iterations"]) == (30, 14, 1.86, 3.0)
    assert (p["exact"]["repairable"], p["llm_reasons"]["solved"], p["llm_no_reasons"]["solved"]) == (16, 16, 16)
    assert (p["llm_reasons"]["mean_excess_cost"], p["llm_no_reasons"]["mean_excess_cost"]) == (0.39, 0.48)
    out["repair"] = res


def equivalence(out: dict) -> None:
    path = RES / "equivalence" / "summary.json"
    s = load(path)
    agree = sum(v["sat_agree"] for v in s.values())
    total = sum(v["completed_cases"] for v in s.values())
    assert agree == total == 228
    out["equivalence"] = {
        "agree": agree, "cases": total,
        "sampled_plans": sum(v["sampled_plans"] for v in s.values()),
        "label_mismatches": sum(v["sample_label_mismatches"] for v in s.values()),
        "test_solver_median_ms": round(1000 * s["test"]["z3_seconds_median"], 1),
        "test_enum_median_ms": round(1000 * s["test"]["engine_seconds_median"], 1),
        "gold_label_mismatches": sum(v["engine_vs_gold_label_mismatches"] for v in s.values()),
        "source": rel(path)}


def figure1(out: dict, cid: str = "test_S5_020") -> None:
    inputs, refs, _, split = sfcommon.load_pack("test-v4")
    case = {c.case_id: c for c in inputs}[cid]
    b = predictions("B", "test")[cid]
    a = predictions("A4", "test")[cid]
    r = replay(case, b)
    assert refs[cid].is_ambiguous and r.status == "completed" and r.selected_plan_id
    assert a.status in ("needs_review", "clarification")
    slots = {s["slot_id"]: s for s in case.candidate_slots}
    plan = sorted((slots[i] for i in r.selected_plan_id.split("|")), key=lambda s: s["start"])
    ev = classify_plan(plan, r.extracted_intent, case.travel_matrix)
    assert ev.is_feasible
    travel = case.travel_matrix[plan[0]["vendor_id"]][plan[1]["vendor_id"]]
    feasible = sum(not v for v in r.predicted_plan_violations.values())
    out["figure1"] = {
        "case_id": cid, "request": case.request_text, "scenario_clock": case.scenario_clock_iso,
        "intent": {k: v for k, v in r.extracted_intent.items() if v is not None},
        "plan": [{"service": s["service"], "vendor": s["vendor_name"], "start": s["start"][11:16],
                  "end": s["end"][11:16], "price": s["price"]} for s in plan],
        "plans": len(r.predicted_plan_violations), "feasible_plans": feasible,
        "total_price": ev.total_price, "utility": round(ev.utility, 3),
        "travel_minutes": travel["travel_minutes"], "travel_km": round(travel["distance_km"], 1),
        "hybrid_status": a.status, "hybrid_reason": a.status_reason,
        "source": [rel(sfcommon.PACKS["test-v4"][0]), pred_path("B", "test"), pred_path("A4", "test")]}


def extras(out: dict) -> None:
    """Numbers quoted in the text that are not scores."""
    fusion = load(RES / "fusion" / "summary.json")
    out["combinations"]["paired_solving_vs_hybrid"] = {
        pack: {p["pair"][0]: round(p["binary_metrics"]["solving_rate"]["mcnemar_exact_p"], 3)
               for p in fusion[pack]["paired"] if p["pair"][1] == "A4"} for pack in ("real", "test")}
    hy = out["test"]["Hybrid"]
    out["derived"] = {"hybrid_test_correct_stops_counting_outside_scope":
                      hy["correct_stop"]["k"] + len(hy["unclear_unsupported"]), "of": hy["correct_stop"]["n"]}
    out["solver_crosscheck_formalizer"] = {}
    for pack in ("test", "real"):
        path = RES / f"formaliser_{pack}" / "z3_checks.jsonl"
        rows = sfcommon.read_jsonl(path)
        out["solver_crosscheck_formalizer"][pack] = {
            "agree": sum(r["agrees_with_engine"] for r in rows), "checked": len(rows), "source": rel(path)}
    out["setup_constants"] = {
        "source": ["code/docs/data-preparation.md", "code/docs/iars-conditions.md", "code/evaluation/adapter.py",
                   "sota_fusion/llm_repair.py", "code/engine/scheduler.py", "collection and ethics record"],
        "shops": 40, "shops_per_category": [7, 7, 7, 7, 6, 6], "packages": 120, "published_packages": 19,
        "public_opening_hours": 23, "generated_opening_hours": 17, "travel_pairs": 1560,
        "slots_synthetic_world": 1212, "slots_real_world": 5656, "dev_cases": 40, "test_cases": 200,
        "respondents": 28, "raw_requests": 56, "real_requests": 55, "real_solvable": 30,
        "real_needs_review": 19, "real_unsupported": 6, "real_slot_cap": 12, "max_services": 3,
        "utility_weights": {"review": 0.6, "proximity": 0.4}, "proximity_scale_km": 20,
        "generator": "gemini-3.1-flash-lite, temperature 0.7", "model": "gemini-3.5-flash-lite, temperature 0",
        "fallback_output_tokens": 2048, "repair_max_iterations": 10, "hand_checked_dev_cases": 40,
        "labels_viewed_test_cases": 9, "llm_only_output_tokens": 65536, "llm_only_input_token_limit": 8863,
        "llm_only_thinking": "medium", "other_calls_thinking": "minimal",
        "model_source": ["sota_fusion/llm_client.py", "code/evaluation/LLM_only_config.py"]}

LOCAL_MODELS = {"qwen3-8b": "Qwen3-8B", "mistral-nemo-12b": "Mistral-Nemo-12B"}
LOCAL_EXPECTED = {  # temperature 0: (correct, false stops, correct stops) for F, then F+S
    ("qwen3-8b", "test"): ((120, 0, 2), (78, 0, 16)),
    ("qwen3-8b", "real"): ((8, 0, 5), (5, 7, 12)),
    ("mistral-nemo-12b", "test"): ((108, 0, 0), (70, 25, 30)),
    ("mistral-nemo-12b", "real"): ((12, 0, 0), (0, 28, 23)),
}
ORDER_EXPECTED = {  # clear requests with a wrong order field, F then F+S
    ("qwen3-8b", "test"): (42, 85), ("qwen3-8b", "real"): (13, 16),
    ("mistral-nemo-12b", "test"): (52, 66), ("mistral-nemo-12b", "real"): (10, 2),
}


def local_replication(out: dict) -> None:
    """Open-model replication (MULTIMODEL_PLAN.md). Recounted from the per-case score records."""
    base = RES / "local"
    analysis = load(base / "analysis.json")
    res = {"temperature0": {}, "temperature07": {}, "errors_exploratory": {}}
    tests = []
    for (model, pack), expected in LOCAL_EXPECTED.items():
        _, refs, _, _ = sfcommon.load_pack(NEW[pack])
        clear = [c for c in refs if not refs[c].is_ambiguous]
        unclear = [c for c in refs if refs[c].is_ambiguous]

        def run(cond, name):
            folder = base / model / cond / NEW[pack] / name
            rows = {r["case_id"]: r for r in sfcommon.read_jsonl(folder / "case_scores.jsonl")}
            assert set(rows) == set(refs), folder
            ok = {c: rows[c]["end_to_end"]["strict_correct"] for c in refs}
            stop = {c: rows[c]["selective_risk"]["abstained"] for c in refs}
            got = (sum(ok[c] for c in clear), sum(stop[c] for c in clear), sum(stop[c] for c in unclear))
            summ = load(folder / "summary.json")
            assert got == (summ["correct"], summ["false_stops"], summ["correct_stops"]), folder
            assert summ["technical_failures"] == 0, folder
            return rows, ok, stop, got

        key = f"{model}_{pack}"
        cell, err, flags = {}, {}, {}
        for i, cond in enumerate(("B", "B-ask")):
            rows, ok, stop, got = run(cond, "t0_s0")
            assert got == expected[i], (model, pack, cond, got)
            flags[cond] = (ok, stop)
            cell[NAMES[cond]] = {"correct": rate(got[0], len(clear)), "false_stop": rate(got[1], len(clear)),
                                 "correct_stop": rate(got[2], len(unclear)),
                                 "source": rel(base / model / cond / NEW[pack] / "t0_s0")}
            done = [c for c in clear if rows[c].get("subtask_fidelity")]
            wrong = [c for c in done if rows[c]["subtask_fidelity"]["intent_fields"]["order"]["fp"]
                     or rows[c]["subtask_fidelity"]["intent_fields"]["order"]["fn"]]
            added = [c for c in wrong if not refs[c].canonical_intent.get("order_edges")]
            assert len(wrong) == ORDER_EXPECTED[(model, pack)][i], (model, pack, cond, len(wrong))
            err[NAMES[cond]] = {"clear_completed": len(done), "order_wrong": len(wrong),
                                "order_given_but_reference_has_none": len(added),
                                "order_wrong_with_reference_order": len(wrong) - len(added)}
        (okb, _), (oka, stopa) = flags["B"], flags["B-ask"]
        lost = [c for c in clear if okb[c] and not oka[c]]
        err["correct_only_for_Formalizer"] = {
            "total": len(lost), "stopped_by_FormalizerStop": sum(stopa[c] for c in lost),
            "misread_by_FormalizerStop": sum(not stopa[c] for c in lost)}
        for h, (i, ids) in {"H1": (1, unclear), "H2": (1, clear), "H3": (0, clear)}.items():
            m = mcnemar([flags["B-ask"][i][c] for c in ids], [flags["B"][i][c] for c in ids])
            tests.append({"model": model, "set": NEW[pack], "hypothesis": h, **m})
        res["temperature0"][key] = cell
        res["errors_exploratory"][key] = err

        seeds = {}
        for cond in ("B", "B-ask"):
            got = [run(cond, f"t0.7_s{k}")[3] for k in range(1, 6)]
            seeds[NAMES[cond]] = {
                m: {"mean": round(sum(g[j] for g in got) / 5, 1), "min": min(g[j] for g in got),
                    "max": max(g[j] for g in got), "values": [g[j] for g in got]}
                for j, m in enumerate(("correct", "false_stop", "correct_stop"))}
            rec = next(r for r in analysis["secondary"]
                       if (r["model"], r["set"], r["condition"]) == (model, NEW[pack], cond))
            assert rec["runs"] == 5 and rec["correct"]["values"] == seeds[NAMES[cond]]["correct"]["values"]
            assert rec["false_stops"]["values"] == seeds[NAMES[cond]]["false_stop"]["values"]
            assert rec["correct_stops"]["values"] == seeds[NAMES[cond]]["correct_stop"]["values"]
        res["temperature07"][key] = seeds

    # Holm step-down over all 12 primary tests
    assert len(tests) == 12
    running = 0.0
    for rank, t in enumerate(sorted(tests, key=lambda r: r["p"])):
        running = max(running, min(1.0, (12 - rank) * t["p"]))
        t["p_holm"] = running
    for t in tests:
        rec = next(r for r in analysis["primary_tests"]
                   if (r["model"], r["set"], r["hypothesis"]) == (t["model"], t["set"], t["hypothesis"]))
        assert math.isclose(t["p"], rec["p"], rel_tol=1e-9) and math.isclose(t["p_holm"], rec["p_holm"], rel_tol=1e-9)
        assert (t["a_only"], t["b_only"]) == (rec["only_f_plus_s"], rec["only_f"])
    verdicts = {}
    for (model, pack) in LOCAL_EXPECTED:
        h = {t["hypothesis"]: t for t in tests if (t["model"], t["set"]) == (model, NEW[pack])}
        stated = [h[k]["a_only"] > h[k]["b_only"] for k in ("H1", "H2")]
        sig = [h[k]["p_holm"] < 0.05 for k in ("H1", "H2")]
        v = "replicated" if all(stated) and all(sig) else "same direction" if all(stated) else "not replicated"
        rec = next(r for r in analysis["verdicts"] if (r["model"], r["set"]) == (model, NEW[pack]))
        assert rec["verdict"] == v
        verdicts[f"{model}_{pack}"] = v
    res["primary_tests"], res["verdicts"] = tests, verdicts
    manifest = load(base / "qwen3-8b" / "B" / "test-v4" / "t0_s0" / "manifest.json")
    res["setup"] = {"llama_cpp_build": manifest["llama_cpp_build"], "quantization": manifest["quantization"],
                    "max_tokens": manifest["sampling"]["max_tokens"], "plan": "sota_fusion/MULTIMODEL_PLAN.md"}
    res["source"] = rel(base / "analysis.json")
    out["local_replication"] = res


def main_tests(out: dict) -> None:
    """Holm step-down over the 18 pairwise tests of the main study (family fixed after seeing results)."""
    pairs = ("Hybrid_vs_Formalizer", "FormalizerStop_vs_Formalizer", "FormalizerStop_vs_Hybrid")
    tests = [{"set": pack, "pair": pair, "measure": m, **out[pack]["paired"][pair][m]}
             for pack in ("test", "real") for pair in pairs
             for m in ("clear_correct", "false_stop", "correct_stop")]
    assert len(tests) == 18
    running = 0.0
    for rank, t in enumerate(sorted(tests, key=lambda r: r["p"])):
        running = max(running, min(1.0, (18 - rank) * t["p"]))
        t["p_holm"] = running
    out["main_tests"] = tests


LLM_RUNS = {"test": "testv4-a3i0-2026-12-22", "real": "realv2-a3i0-2026-12-22"}
OLD_LLM_RUNS = {"test": "test200-a3i0-2026-11-29", "real": "real55-a3i0-2026-11-30"}


def llm_only(out: dict) -> None:
    """LLM-only (A3I-0) on the corrected inputs, its errors, the earlier run, and the repeat of failed calls."""

    def score(path, refs, split):
        preds = {p.case_id: p for p in load_predictions(path)}
        assert set(preds) == set(refs), path
        return preds, {c: score_case(refs[c], preds[c], split=split) for c in refs}

    res = {}
    for pack in ("test", "real"):
        _, refs, _, split = sfcommon.load_pack(NEW[pack])
        clear = [c for c in refs if not refs[c].is_ambiguous]
        unclear = [c for c in refs if refs[c].is_ambiguous]
        path = sfcommon.CODE / "results" / LLM_RUNS[pack] / "predictions.jsonl"
        preds, rec = score(path, refs, split)
        stop = {c: rec[c]["selective_risk"]["abstained"] for c in refs}
        assert not any(rec[c]["outcome"] == "correct" for c in unclear)
        failed = [c for c in refs if rec[c]["outcome"] == "technical_failure"]
        why, clash, feasible = Counter(), [0, 0], [0, 0]
        for c in clear:
            if preds[c].status != "completed":
                continue
            exact = rec[c]["subtask_fidelity"]["intent_exact_match"]
            ids = [x for x in (preds[c].presented_plan_ids or refs[c].plan_violations) if x in refs[c].plan_violations]
            marked = preds[c].predicted_plan_violations or {}
            labels = all(set(marked.get(x, ())) == set(refs[c].plan_violations[x]) for x in ids)
            for x in ids:
                cell = clash if refs[c].plan_violations[x] else feasible
                cell[0] += bool(marked.get(x))
                cell[1] += 1
            if rec[c]["outcome"] != "correct":
                why["wrong_intent" if not exact else "right_intent_inexact_codes" if not labels
                    else "selected_plan_only"] += 1
        item = {
            "correct": rate(sum(rec[c]["outcome"] == "correct" for c in clear), len(clear)),
            "false_stop": rate(sum(stop[c] for c in clear), len(clear)),
            "correct_stop": rate(sum(stop[c] for c in unclear), len(unclear)),
            "truncated": sum(p.universe_status == "universe_truncated" for p in preds.values()),
            "technical_failures": {
                "total": len(failed), "clear": sum(c in clear for c in failed),
                "unclear": sum(c in unclear for c in failed),
                "by_status": dict(Counter(preds[c].status for c in failed))},
            "wrong_completed_clear": {"total": sum(why.values()), **dict(why)},
            "clashing_plans_marked": {"marked": clash[0], "of": clash[1]},
            "feasible_plans_marked_clashing": {"marked": feasible[0], "of": feasible[1]},
            "source": rel(path),
        }

        # earlier run on the inputs that left unclear requests without candidates
        _, old_refs, _, old_split = sfcommon.load_pack(pack)
        old_path = sfcommon.CODE / "results" / OLD_LLM_RUNS[pack] / "predictions.jsonl"
        _, old_rec = score(old_path, old_refs, old_split)
        assert set(old_refs) == set(refs) and {c for c in old_refs if old_refs[c].is_ambiguous} == set(unclear)
        old_stop = [old_rec[c]["selective_risk"]["abstained"] for c in unclear]
        m = mcnemar(old_stop, [stop[c] for c in unclear])
        item["earlier_run_correct_stop"] = {
            "old": sum(old_stop), "new": item["correct_stop"]["k"], "of": len(unclear),
            "only_old": m["a_only"], "only_new": m["b_only"], "p": m["p"], "source": rel(old_path)}
        res[pack] = item

    _, refs, _, split = sfcommon.load_pack(NEW["test"])
    path = RES / "a3i0_rerun" / NEW["test"] / "predictions.jsonl"
    _, rec = score(path, refs, split)
    res["test"]["rerun_of_failed_calls"] = {
        "correct": sum(r["outcome"] == "correct" for r in rec.values()),
        "false_stop": sum(rec[c]["selective_risk"]["abstained"] for c in refs if not refs[c].is_ambiguous),
        "correct_stop": sum(rec[c]["selective_risk"]["abstained"] for c in refs if refs[c].is_ambiguous),
        "technical_failures": sum(r["outcome"] == "technical_failure" for r in rec.values()),
        "source": rel(path)}

    t, r = res["test"], res["real"]
    counts = lambda x: tuple(x[k]["k"] for k in ("correct", "false_stop", "correct_stop"))
    assert counts(t) == (59, 0, 27) and counts(r) == (5, 0, 13)
    assert (t["truncated"], r["truncated"]) == (123, 47)
    assert t["technical_failures"] == {"total": 21, "clear": 20, "unclear": 1, "by_status": {"unavailable": 21}}
    assert r["technical_failures"] == {"total": 3, "clear": 3, "unclear": 0,
                                       "by_status": {"schema_invalid": 2, "unavailable": 1}}
    assert t["wrong_completed_clear"] == {"total": 85, "right_intent_inexact_codes": 80,
                                          **{k: v for k, v in t["wrong_completed_clear"].items()
                                             if k not in ("total", "right_intent_inexact_codes")}}
    assert r["wrong_completed_clear"] == {"total": 22, "wrong_intent": 14, "right_intent_inexact_codes": 5,
                                          "selected_plan_only": 3}
    assert (t["clashing_plans_marked"], r["clashing_plans_marked"]) == (
        {"marked": 3712, "of": 3718}, {"marked": 773, "of": 776})
    assert (t["feasible_plans_marked_clashing"], r["feasible_plans_marked_clashing"]) == (
        {"marked": 32, "of": 490}, {"marked": 42, "of": 395})
    for x, want in ((t, (27, 27, 2, 2)), (r, (22, 13, 9, 0))):
        e = x["earlier_run_correct_stop"]
        assert (e["old"], e["new"], e["only_old"], e["only_new"]) == want
    assert round(r["earlier_run_correct_stop"]["p"], 4) == 0.0039
    q = t["rerun_of_failed_calls"]
    assert (q["correct"], q["false_stop"], q["correct_stop"], q["technical_failures"]) == (68, 0, 27, 2)
    out["llm_only"] = res


def main() -> None:
    out: dict = {"note": "All results with the hosted model are complete. Local replication is complete."}
    reading_and_stopping(out)
    main_tests(out)
    categories(out)
    repair(out)
    equivalence(out)
    figure1(out)
    extras(out)
    local_replication(out)
    llm_only(out)
    (HERE / "numbers.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
