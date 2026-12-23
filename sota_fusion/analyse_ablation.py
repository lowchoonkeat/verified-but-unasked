"""The analyses of ABLATION_PLAN.md. Reads results/local (F, F+S) and results/local_ablation.

    python analyse_ablation.py        # writes results/local_ablation/analysis.json and analysis.md

Reading = exact match of extracted_intent with the reference intent (the repository's score_intent)
on clear requests, whether or not the model also stopped. Missing or incomplete runs are 'missing'.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import sfcommon
from sfcommon import read_jsonl, write_json

import llm_formaliser
from analyse_local import MODELS, SEEDS, SETS, SIZES, holm
from evaluation.adapter import A3I0_REQUEST_STATUSES
from evaluation.scoring import score_intent

LOCAL = sfcommon.RESULTS / "local"
ABLATION = sfcommon.RESULTS / "local_ablation"
# table name -> (root, folder name)
CONDITIONS = {"F": (LOCAL, "B"), "F+S": (LOCAL, "B-ask"), "FIELDS": (ABLATION, "FIELDS"),
              "RULE": (ABLATION, "RULE"), "NEUTRAL": (ABLATION, "NEUTRAL"), "NO-ORDER": (ABLATION, "NO-ORDER"),
              "IRRELEVANT": (ABLATION, "IRRELEVANT")}
TESTS = {"A1": "NEUTRAL", "A2": "NO-ORDER", "A3": "IRRELEVANT"}  # F+S against this
FAMILY = 12


def mcnemar(a: list[bool], b: list[bool]) -> dict:
    """Exact two-sided test. b = only the first is right, c = only the second."""
    x = sum(i and not j for i, j in zip(a, b))
    y = sum(j and not i for i, j in zip(a, b))
    n = x + y
    p = 1.0 if n == 0 else min(1.0, 2 * sum(math.comb(n, i) for i in range(min(x, y) + 1)) / 2 ** n)
    return {"b": x, "c": y, "p": p}


def intent_from_call(data) -> dict | None:
    """The intent exactly as the adapters derive it from one journalled answer."""
    if data is None:
        return None
    if "request_status" in data and data["request_status"] not in A3I0_REQUEST_STATUSES:
        return None
    return llm_formaliser.to_intent(data)


def read_run(root: Path, model: str, folder: str, pack: str, temperature: float, seed: int) -> dict | None:
    """{case_id: {prediction, record, call_intent}} of a complete run, else None."""
    out = root / model / folder / pack / f"t{temperature:g}_s{seed}"
    if not (out / "summary.json").exists():
        return None
    preds = {p["case_id"]: p for p in read_jsonl(out / "predictions.jsonl")}
    records = {r["case_id"]: r for r in read_jsonl(out / "case_scores.jsonl")}
    calls = {r["case_id"]: r for r in read_jsonl(out / "calls.jsonl") if r.get("status") == "ok"}
    ids = {c.case_id for c in sfcommon.load_pack(pack)[0]}
    if not (set(preds) == set(records) == ids and ids <= set(calls)):
        return None
    return {c: {"pred": preds[c], "record": records[c], "call_intent": intent_from_call(calls[c]["data"])}
            for c in ids}


def intent_mismatches(run: dict) -> list[str]:
    """Cases where the stored extracted_intent is not the cleaned journalled answer."""
    return sorted(c for c, r in run.items() if r["pred"].get("extracted_intent") != r["call_intent"])


def measures(run: dict, refs: dict, *, from_calls: bool) -> dict:
    clear = sorted(c for c in run if not refs[c].is_ambiguous)
    unclear = sorted(c for c in run if refs[c].is_ambiguous)
    intents = {c: run[c]["call_intent"] if from_calls else run[c]["pred"].get("extracted_intent") for c in run}
    exact, invented = {}, {}
    for c, intent in intents.items():
        if intent is None:  # unreadable answer: not read, nothing invented
            exact[c], invented[c] = False, False
            continue
        ok, fields = score_intent(intent, refs[c].canonical_intent)
        o = fields["order"]
        exact[c], invented[c] = ok, o["fp"] == 1 and o["fn"] == 0 and o["tp"] == 0
    stop = {c: run[c]["record"]["selective_risk"]["abstained"] for c in run}
    return {
        "exact": exact, "intents": intents, "clear": clear,
        "counts": {
            "n_clear": len(clear), "n_unclear": len(unclear),
            "reading_exact_clear": sum(exact[c] for c in clear),
            "invented_order_clear": sum(invented[c] for c in clear),
            "invented_order_all": sum(invented.values()),
            "false_stops": sum(stop[c] for c in clear), "correct_stops": sum(stop[c] for c in unclear),
            "technical_failures": sum(run[c]["record"]["outcome"] == "technical_failure" for c in run),
        },
    }


def analyse() -> dict:
    loaded, mismatches = {}, []
    for model in MODELS:
        for pack in SETS:
            for name, (root, folder) in CONDITIONS.items():
                for t, seed in [(0.0, 0)] + [(0.7, s) for s in SEEDS]:
                    run = read_run(root, model, folder, pack, t, seed)
                    loaded[model, pack, name, t, seed] = run
                    if run is not None:
                        bad = intent_mismatches(run)
                        if bad:
                            mismatches.append({"model": model, "set": pack, "condition": name,
                                               "temperature": t, "seed": seed, "cases": bad})
    # any mismatch at all: recompute every condition from the journalled answers
    from_calls = bool(mismatches)

    refs = {pack: sfcommon.load_pack(pack)[1] for pack in SETS}
    got = {k: None if v is None else measures(v, refs[k[1]], from_calls=from_calls) for k, v in loaded.items()}

    primary, temp0, agreement, neutral_vs_f, seeds = [], [], [], [], []
    for model in MODELS:
        for pack in SETS:
            zero = {n: got[model, pack, n, 0.0, 0] for n in CONDITIONS}
            for name, m in zero.items():
                temp0.append({"model": model, "set": pack, "condition": name,
                              **(m["counts"] if m else {"status": "missing"})})

            def pair(a, b):
                ma, mb = zero[a], zero[b]
                if ma is None or mb is None:
                    return {"status": "missing"}
                ids = ma["clear"]
                return {"status": "ok", "n": len(ids), "first": sum(ma["exact"][c] for c in ids),
                        "second": sum(mb["exact"][c] for c in ids),
                        **mcnemar([ma["exact"][c] for c in ids], [mb["exact"][c] for c in ids])}

            for tid, other in TESTS.items():
                primary.append({"test": tid, "model": model, "set": pack, "comparison": f"F+S vs {other}",
                                **pair("F+S", other)})
            for other in ("NEUTRAL", "IRRELEVANT"):
                neutral_vs_f.append({"model": model, "set": pack, "condition": other, **pair(other, "F")})
            for a, b in (("FIELDS", "F"), ("RULE", "F+S")):
                row = {"model": model, "set": pack, "pair": f"{a} vs {b}"}
                if zero[a] is None or zero[b] is None:
                    row["status"] = "missing"
                else:
                    same = [c for c in zero[a]["intents"] if zero[a]["intents"][c] == zero[b]["intents"][c]]
                    row.update(status="ok", n=len(zero[a]["intents"]), same_intent=len(same),
                               n_clear=len(zero[a]["clear"]),
                               same_intent_clear=len(set(same) & set(zero[a]["clear"])))
                agreement.append(row)
            for name in ("F", "F+S", "NEUTRAL", "IRRELEVANT", "NO-ORDER"):
                runs = {s: got[model, pack, name, 0.7, s] for s in SEEDS}
                done = [m["counts"] for m in runs.values() if m]
                row = {"model": model, "set": pack, "condition": name, "runs": len(done),
                       "missing_seeds": [s for s, m in runs.items() if m is None]}
                for key in ("reading_exact_clear", "invented_order_clear", "false_stops", "correct_stops"):
                    if done:
                        values = [c[key] for c in done]
                        row[key] = {"mean": round(sum(values) / len(values), 1), "min": min(values),
                                    "max": max(values), "values": values}
                seeds.append(row)

    adjusted = holm([r.get("p") for r in primary], m=FAMILY)
    for row, p in zip(primary, adjusted):
        row["p_holm"] = p
    return {"alpha": 0.05, "holm_family": FAMILY, "intent_source": "calls.jsonl" if from_calls else "extracted_intent",
            "intent_mismatches": mismatches, "primary_tests": primary, "neutral_vs_f_no_claim": neutral_vs_f,
            "intent_agreement": agreement, "temperature0": temp0, "seeds_t0.7": seeds}


def markdown(a: dict) -> str:
    def p(x):
        return "-" if x is None else f"{x:.3g}"

    out = ["# Ablation analysis (ABLATION_PLAN.md)", "", f"Intent source: {a['intent_source']}; "
           f"runs with a stored/journalled mismatch: {len(a['intent_mismatches'])}.", "",
           "## Primary: reading on clear requests, F+S against the other (b = only F+S right)", "",
           "| Test | Model | Set | F+S | Other | b | c | p | Holm (m=12) |", "|---|---|---|---|---|---|---|---|---|"]
    for r in a["primary_tests"]:
        cells = [r[k] for k in ("first", "second", "b", "c")] if r["status"] == "ok" else ["missing"] * 4
        out.append(f"| {r['test']} {r['comparison']} | {r['model']} | {r['set']} | "
                   + " | ".join(map(str, cells)) + f" | {p(r.get('p'))} | {p(r['p_holm'])} |")
    out += ["", "## Added text against F (no claim)", "",
            "| Model | Set | Condition | With text | F | b | c | p |", "|---|---|---|---|---|---|---|---|"]
    for r in a["neutral_vs_f_no_claim"]:
        cells = [r[k] for k in ("first", "second", "b", "c")] if r["status"] == "ok" else ["missing"] * 4
        out.append(f"| {r['model']} | {r['set']} | {r['condition']} | " + " | ".join(map(str, cells))
                   + f" | {p(r.get('p'))} |")
    out += ["", "## Same extracted intent, case by case", "",
            "| Model | Set | Pair | All cases | Clear cases |", "|---|---|---|---|---|"]
    for r in a["intent_agreement"]:
        cells = [f"{r['same_intent']}/{r['n']}", f"{r['same_intent_clear']}/{r['n_clear']}"] \
            if r["status"] == "ok" else ["missing"] * 2
        out.append(f"| {r['model']} | {r['set']} | {r['pair']} | " + " | ".join(cells) + " |")
    keys = ("reading_exact_clear", "invented_order_clear", "invented_order_all", "false_stops", "correct_stops",
            "technical_failures")
    out += ["", "## Temperature 0", "", "| Model | Set | Condition | Read (clear) | Invented order (clear) | "
            "Invented order (all) | False stops | Correct stops | Technical failures |",
            "|---|---|---|---|---|---|---|---|---|"]
    for r in a["temperature0"]:
        out.append(f"| {r['model']} | {r['set']} | {r['condition']} | "
                   + " | ".join(str(r.get(k, "missing")) for k in keys) + " |")
    keys = ("reading_exact_clear", "invented_order_clear", "false_stops", "correct_stops")
    out += ["", "## Temperature 0.7, seeds 1-5: mean (min-max)", "", "| Model | Set | Condition | Runs | "
            "Read (clear) | Invented order (clear) | False stops | Correct stops |", "|---|---|---|---|---|---|---|---|"]
    for r in a["seeds_t0.7"]:
        cells = [f"{r[k]['mean']} ({r[k]['min']}-{r[k]['max']})" if k in r else "missing" for k in keys]
        out.append(f"| {r['model']} | {r['set']} | {r['condition']} | {r['runs']} | " + " | ".join(cells) + " |")
    return "\n".join(out) + "\n"


def main() -> None:
    a = analyse()
    write_json(ABLATION / "analysis.json", a)
    (ABLATION / "analysis.md").write_text(markdown(a), encoding="utf-8")
    print(json.dumps({"intent_source": a["intent_source"], "mismatch_runs": len(a["intent_mismatches"]),
                      "set_sizes": SIZES}))


if __name__ == "__main__":
    main()
