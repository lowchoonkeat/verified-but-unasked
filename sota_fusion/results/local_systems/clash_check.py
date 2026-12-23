"""Descriptive: on clear requests that LLM-only completed, how many truly clashing plans were marked as clashing.
Run from sota_fusion: python results/local_systems/clash_check.py"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import sfcommon  # noqa: E402

HERE = Path(__file__).resolve().parent
out = []
for pack in ("test-v4", "real-v2"):
    refs = sfcommon.load_pack(pack)[1]
    cells = {m: HERE / m / "A3I-0" / pack for m in ("qwen3-8b", "mistral-nemo-12b")}
    if pack == "real-v2":
        cells["hosted"] = sfcommon.CODE / "results/realv2-a3i0-2026-12-22"
    for model, folder in cells.items():
        rows = [json.loads(x) for x in (folder / "predictions.jsonl").read_text(encoding="utf-8").splitlines()]
        n = cases = shown = clash = marked = hit = 0
        for p in rows:
            ref = refs[p["case_id"]]
            if p["condition"] != "A3I-0" or ref.is_ambiguous or p["status"] != "completed":
                continue
            cases += 1
            for plan, codes in (p["predicted_plan_violations"] or {}).items():
                shown += 1
                true = bool(ref.plan_violations[plan])
                clash += true
                marked += bool(codes)
                hit += true and bool(codes)
        out.append(dict(model=model, set=pack, completed_clear_cases=cases, plans=shown, truly_clashing=clash,
                        marked_clashing=marked, marked_and_clashing=hit))
        print(out[-1])
(HERE / "clash_check.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
