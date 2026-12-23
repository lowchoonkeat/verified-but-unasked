"""Tables and the 8 primary tests of LOCAL_SYSTEMS_PLAN.md.

    python analyse_local_systems.py

Primary: for each local model and set, Hybrid (A4) against Formalizer+Stop on correct answers to
clear requests (P1) and correct stops on unclear ones (P2). Exact McNemar, Holm over all 8.
A cell that is not complete is "missing"; Holm needs all 8 tests. Everything else is descriptive.
The A4-typed table (LOCAL_HYBRID_TYPED_PLAN.md) is exploratory: uncorrected p, not among the 8.
"""

from __future__ import annotations

import json

import sfcommon
from sfcommon import RESULTS, read_jsonl, write_json

from analyse_repair_hard import holm, mcnemar_exact
from run_local import tally

from evaluation.scoring import ConditionPrediction, score_case

OUT = RESULTS / "local_systems"
LOCAL = RESULTS / "local"
MODELS = ("qwen3-8b", "mistral-nemo-12b")
SETS = {"test-v4": "test", "real-v2": "real"}  # new pack -> key in sfcommon.LOGGED
TESTS = (("P1", "correct answers on clear requests", False), ("P2", "correct stops on unclear requests", True))
ALPHA = 0.05


def load_cell(folder, ids: set) -> list | None:
    """case_scores of a finished run over exactly these cases, else None."""
    if not (folder / "summary.json").exists():
        return None
    rows = read_jsonl(folder / "case_scores.jsonl")
    return rows if len(rows) == len(ids) and {r["case_id"] for r in rows} == ids else None


def rescored(system: str, pack: str) -> list | None:
    """A logged run (old pack, same texts) scored again with the new pack's references."""
    _, refs, _, split = sfcommon.load_pack(pack)
    path = sfcommon.CODE / "results" / sfcommon.LOGGED[system][SETS[pack]] / "predictions.jsonl"
    preds = {p["case_id"]: p for p in read_jsonl(path) if p["condition"] == system}
    if set(preds) != set(refs):
        return None
    return [score_case(refs[i], ConditionPrediction.from_dict(preds[i]), split=split) for i in refs]


def row(model: str, pack: str, system: str, records, truncated=None) -> dict:
    base = {"model": model, "set": pack, "system": system}
    if records is None:
        return {**base, "status": "missing"}
    return {**base, **tally(records), "universe_truncated": truncated}


def hosted_llm_only(pack: str, results_root, rerun_root) -> dict:
    """The hosted A3I-0 row: the complete re-run copy if there is one, else the original run."""
    _, refs, _, split = sfcommon.load_pack(pack)
    have = 0
    for folder in (rerun_root / pack, results_root / f"{pack.replace('-', '')}-a3i0-2026-12-22"):
        rows = [p for p in read_jsonl(folder / "predictions.jsonl") if p["condition"] == "A3I-0"]
        preds = {p["case_id"]: p for p in rows}
        have = max(have, len(set(preds) & set(refs)))
        if len(rows) == len(refs) and set(preds) == set(refs):
            records = [score_case(refs[i], ConditionPrediction.from_dict(preds[i]), split=split) for i in refs]
            truncated = sum(p["universe_status"] == "universe_truncated" for p in rows)
            return {**row("hosted", pack, "hosted LLM-only (A3I-0)", records, truncated), "source": str(folder)}
    return {**row("hosted", pack, "hosted LLM-only (A3I-0)", None), "have": have, "need": len(refs)}


def accepted_proposals(folder) -> int:
    """Proposals that passed the repo's validation (last successful attempt of each case)."""
    last = {r["case_id"]: r["proposal_count"] for r in read_jsonl(folder / "model_attempts.jsonl")
            if r.get("status") == "ok"}
    return sum(last.values())


def exploratory(local_root, systems_root) -> dict:
    counts, tests = [], []
    measures = (("correct answers", False, lambda r: bool(r["end_to_end"]["strict_correct"])),
                ("false stops", False, lambda r: r["selective_risk"]["false_abstention"] is True),
                ("correct stops", True, lambda r: r["selective_risk"]["safe_abstention"] is True))
    for pack in SETS:
        ids = set(sfcommon.load_pack(pack)[1])
        grammar = rescored("A2", pack)
        for model in MODELS:
            cells = {}
            for system in ("A4-typed", "A4"):
                folder = systems_root / model / system / pack
                cells[system] = load_cell(folder, ids)
                entry = row(model, pack, system, cells[system])
                if cells[system] is not None:
                    entry["accepted_proposals"] = accepted_proposals(folder)
                counts.append(entry)
            counts.append(row(model, pack, "grammar alone (A2)", grammar))
            counts.append(row(model, pack, "F+S", load_cell(local_root / model / "B-ask" / pack / "t0_s0", ids)))
            for name, unclear, value in measures:
                test = {"model": model, "set": pack, "outcome": name}
                if cells["A4-typed"] is None or grammar is None:
                    test["status"] = "missing"
                else:
                    other = {r["case_id"]: value(r) for r in grammar}
                    pairs = [(value(r), other[r["case_id"]]) for r in cells["A4-typed"]
                             if r["strata"]["is_ambiguous"] is unclear]
                    b = sum(x and not y for x, y in pairs)
                    c = sum(y and not x for x, y in pairs)
                    test.update(n=len(pairs), typed=sum(x for x, _ in pairs), grammar=sum(y for _, y in pairs),
                                only_typed=b, only_grammar=c, p_uncorrected=mcnemar_exact(b, c))
                tests.append(test)
    return {"counts": counts, "tests_against_grammar": tests}


def analyse(local_root=LOCAL, systems_root=OUT, results_root=sfcommon.CODE / "results",
            rerun_root=RESULTS / "a3i0_rerun") -> dict:
    tests, table = [], []
    for pack in SETS:
        _, refs, _, _ = sfcommon.load_pack(pack)
        ids = set(refs)
        for model in MODELS:
            stop = load_cell(local_root / model / "B-ask" / pack / "t0_s0", ids)
            table.append(row(model, pack, "F+S", stop))
            hybrid = None
            for system in ("A4", "A3I-0"):
                folder = systems_root / model / system / pack
                records = load_cell(folder, ids)
                truncated = None
                if records is not None:
                    truncated = sum(p["universe_status"] == "universe_truncated"
                                    for p in read_jsonl(folder / "predictions.jsonl"))
                table.append(row(model, pack, system, records, truncated))
                if system == "A4":
                    hybrid = records
            for name, meaning, unclear in TESTS:
                test = {"model": model, "set": pack, "test": name, "outcome": meaning}
                if stop is None or hybrid is None:
                    test["status"] = "missing"
                else:
                    def value(r):
                        if unclear:
                            return r["selective_risk"]["safe_abstention"] is True
                        return bool(r["end_to_end"]["strict_correct"])

                    other = {r["case_id"]: value(r) for r in stop}
                    pairs = [(value(r), other[r["case_id"]]) for r in hybrid
                             if r["strata"]["is_ambiguous"] is unclear]
                    b = sum(x and not y for x, y in pairs)
                    c = sum(y and not x for x, y in pairs)
                    test.update(n=len(pairs), hybrid=sum(x for x, _ in pairs), f_plus_s=sum(y for _, y in pairs),
                                only_hybrid=b, only_f_plus_s=c, p=mcnemar_exact(b, c))
                tests.append(test)
        for system, label in (("A2", "grammar alone (A2)"), ("A4", "hosted Hybrid (A4)")):
            table.append(row("-" if system == "A2" else "hosted", pack, label, rescored(system, pack)))
        table.append(hosted_llm_only(pack, results_root, rerun_root))
    complete = all("p" in t for t in tests)
    adjusted = holm([t["p"] for t in tests]) if complete else [None] * len(tests)
    for test, value_ in zip(tests, adjusted):
        if "p" in test:
            test["holm_p"] = value_ if complete else "missing"
            test["significant"] = value_ < ALPHA if complete else "missing"
    return {"primary_tests": tests, "descriptive": table,
            "exploratory_typed": exploratory(local_root, systems_root)}


def markdown(result: dict) -> str:
    def num(value):
        return value if isinstance(value, str) else f"{value:.3g}"

    lines = ["# Hybrid and LLM-only with local models", "",
             "## Primary: Hybrid against Formalizer+Stop (exact McNemar, Holm over 8)", "",
             "| Model | Set | Test | n | Hybrid | F+S | Only Hybrid | Only F+S | p | Holm p |",
             "|" + "---|" * 10]
    for t in result["primary_tests"]:
        head = f"| {t['model']} | {t['set']} | {t['test']} |"
        if t.get("status") == "missing":
            lines.append(head + " missing |" * 7)
        else:
            lines.append(head + f" {t['n']} | {t['hybrid']} | {t['f_plus_s']} | {t['only_hybrid']} | "
                         f"{t['only_f_plus_s']} | {num(t['p'])} | {num(t['holm_p'])} |")
    lines += ["", "## Descriptive counts (LLM-only is scored on the plans it was shown)", "",
              "| Model | Set | System | Correct / clear | False stops | Correct stops / unclear | "
              "Technical failures | Truncated |", "|" + "---|" * 8]
    for r in result["descriptive"]:
        head = f"| {r['model']} | {r['set']} | {r['system']} |"
        if r.get("status") == "missing":
            have = f" (have {r['have']}/{r['need']})" if "have" in r else ""
            lines.append(head + f" missing{have} |" + " missing |" * 4)
        else:
            truncated = "-" if r["universe_truncated"] is None else r["universe_truncated"]
            lines.append(head + f" {r['correct']}/{r['n_clear']} | {r['false_stops']} | "
                         f"{r['correct_stops']}/{r['n_unclear']} | {r['technical_failures']} | {truncated} |")
    typed = result["exploratory_typed"]
    lines += ["", "## Exploratory (post hoc): Hybrid with typed values", "",
              "| Model | Set | System | Correct / clear | False stops | Correct stops / unclear | "
              "Technical failures | Accepted proposals |", "|" + "---|" * 8]
    for r in typed["counts"]:
        head = f"| {r['model']} | {r['set']} | {r['system']} |"
        if r.get("status") == "missing":
            lines.append(head + " missing |" * 5)
        else:
            lines.append(head + f" {r['correct']}/{r['n_clear']} | {r['false_stops']} | "
                         f"{r['correct_stops']}/{r['n_unclear']} | {r['technical_failures']} | "
                         f"{r.get('accepted_proposals', '-')} |")
    lines += ["", "Exploratory: A4-typed against the grammar alone, exact McNemar, p not corrected.", "",
              "| Model | Set | Outcome | n | A4-typed | A2 | Only typed | Only A2 | p (uncorrected) |",
              "|" + "---|" * 9]
    for t in typed["tests_against_grammar"]:
        head = f"| {t['model']} | {t['set']} | {t['outcome']} |"
        if t.get("status") == "missing":
            lines.append(head + " missing |" * 6)
        else:
            lines.append(head + f" {t['n']} | {t['typed']} | {t['grammar']} | {t['only_typed']} | "
                         f"{t['only_grammar']} | {num(t['p_uncorrected'])} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    result = analyse()
    write_json(OUT / "analysis.json", result)
    (OUT / "analysis.md").write_text(markdown(result), encoding="utf-8")
    print(markdown(result))


if __name__ == "__main__":
    main()
