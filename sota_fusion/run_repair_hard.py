"""LLM-guided repair loop of the main study with a local model, per REPAIR_HARD_PLAN.md.

    python local_server.py start --model qwen3-8b
    python run_repair_hard.py --model qwen3-8b --mode reasons --group 1 2 3
    python run_repair_hard.py --model qwen3-8b --mode noreason --group 1 2 3
    python run_repair_hard.py --model qwen3-8b --mode reasons --group dev    # trial only

llm_repair.run_loop, its prompt and its limit of 10 proposals are used unchanged (accepting
customer, temperature 0, seed 0). An unreadable answer is one invalid proposal. One record per
finished case; a rerun skips those and replays journalled calls.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import sfcommon
from sfcommon import append_jsonl, read_jsonl, write_json

import llm_repair
import repair_hard_cases
from local_client import LocalJSON, ProviderError, sampling_params

OUT = repair_hard_cases.OUT
MODES = ("reasons", "noreason")
GROUPS = ("1", "2", "3", "dev")
# REPAIR_HARD_PLAN.md, deviations: decoding limits the length of the explanation and the written form of the value.
EXPLANATION_MAX = 300
VALUE_FORM = r"^(drop|[0-2][0-9]:[0-5][0-9]|[0-9]{1,5}(\.[0-9]{1,2})?)$"  # HH:MM, a number, or drop
DECODE_SCHEMA = copy.deepcopy(llm_repair.SCHEMA)
DECODE_SCHEMA["properties"]["explanation"]["maxLength"] = EXPLANATION_MAX
DECODE_SCHEMA["properties"]["new_value"]["pattern"] = VALUE_FORM


def limited(client):
    """The same client with DECODE_SCHEMA in place of the schema of run_loop."""
    return lambda system, prompt, _schema, *, tag: client(system, prompt, DECODE_SCHEMA, tag=tag)


def load_cases(groups) -> list[dict]:
    cases = []
    numbered = {g for g in groups if g != "dev"}
    if numbered:
        rows = json.loads((OUT / "cases.json").read_text(encoding="utf-8"))
        cases += [c for c in rows if str(c["group"]) in numbered]
    if "dev" in groups:
        if numbered:
            raise SystemExit("run the dev trial on its own: it is not part of the analysis")
        cases += repair_hard_cases.one_change_cases("dev-v4")
    return cases


def run_dir(model: str, mode: str, dev: bool) -> Path:
    return OUT / "dev" / model / mode if dev else OUT / model / mode


def record_for(case: dict, result: dict, *, model: str, mode: str, seconds: float) -> dict:
    record = {"case_id": case["case_id"], "group": case["group"], "model": model, "mode": mode,
              "min_changes": case["min_changes"], "exact_changed": case["exact_changed"],
              "exact_cost": case["exact_cost"], **result, "seconds": round(seconds, 3)}
    record["solved_minimum"] = bool(result["success"] and len(result["changed"]) == case["min_changes"])
    if result["success"]:
        record["excess_cost"] = round(result["cost"] - case["exact_cost"], 9)
        record["excess_changes"] = len(result["changed"]) - case["min_changes"]
    return record


def run(cases: list[dict], client, out: Path, *, model: str, mode: str, progress: bool = False) -> list[dict]:
    path = out / "records.jsonl"
    done = {r["case_id"] for r in read_jsonl(path)}
    for case in cases:
        if case["case_id"] in done:
            continue
        started = time.monotonic()
        result = llm_repair.run_loop(case["case_id"], case["intent"], case["clock"], client,
                                     no_reason=mode == "noreason")
        record = record_for(case, result, model=model, mode=mode, seconds=time.monotonic() - started)
        append_jsonl(path, record)
        if progress:
            print(f"{case['case_id']}: success {record['success']}, proposals {record['iterations']}, "
                  f"changes {len(record['changed'])}/{case['min_changes']}, {record['seconds']} s", flush=True)
    return read_jsonl(path)


def manifest_for(model: str, mode: str, server: dict, cases: list[dict]) -> dict:
    def sha(name: str) -> str:
        return hashlib.sha256((sfcommon.HERE / name).read_bytes()).hexdigest()

    return {
        "model": model, "mode": mode, "model_file": server["file"], "quantization": server["quantization"],
        "gguf_sha256": server["sha256"], "llama_cpp_build": server.get("build_info"),
        "server": {k: server.get(k) for k in ("cmd", "slots", "ctx_per_slot", "n_ctx_per_slot")},
        "sampling": sampling_params(model, 0.0, 0), "max_iterations": llm_repair.MAX_ITERATIONS,
        "system": llm_repair.SYSTEM, "schema": DECODE_SCHEMA,
        "cases_sha256": hashlib.sha256(json.dumps(cases).encode("utf-8")).hexdigest(),
        "llm_repair_sha256": sha("llm_repair.py"), "repair_sha256": sha("repair.py"),
        "plan_sha256": sha("REPAIR_HARD_PLAN.md"),
    }


def write_manifest(out: Path, meta: dict) -> None:
    path = out / "manifest.json"
    if path.exists():
        saved = json.loads(path.read_text(encoding="utf-8"))
        fixed = ("model", "mode", "gguf_sha256", "llama_cpp_build", "sampling", "max_iterations", "system",
                 "schema", "llm_repair_sha256", "repair_sha256", "cases_sha256")
        differs = [k for k in fixed if saved.get(k) != meta.get(k)]
        if differs:
            raise SystemExit(f"{out} holds a run that differs in {', '.join(differs)}; move it before running")
        meta["created_utc"] = saved["created_utc"]
    else:
        meta["created_utc"] = datetime.now(timezone.utc).isoformat()
    write_json(path, meta)


def main() -> None:
    import local_server
    from run_local import current_server

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", choices=sorted(local_server.MODELS), required=True)
    ap.add_argument("--mode", choices=MODES, required=True)
    ap.add_argument("--group", nargs="+", choices=GROUPS, required=True)
    ap.add_argument("--shard", type=int, choices=range(4), default=None, help="run every 4th case, in its own folder")
    args = ap.parse_args()
    server = current_server(args.model)
    dev = "dev" in args.group
    cases = load_cases(args.group)
    out = run_dir(args.model, args.mode, dev)
    # one manifest per directory: it hashes the whole case set, not the groups of this call
    write_manifest(out, manifest_for(args.model, args.mode, server,
                                     cases if dev else load_cases(("1", "2", "3"))))
    if args.shard is not None:  # one process per shard: Z3's default context is not thread safe
        cases = cases[args.shard::4]
        out = out / f"shard{args.shard}"
    client = LocalJSON(out / "calls.jsonl", model=args.model, gguf_sha256=server["sha256"],
                       base_url=f"http://127.0.0.1:{server['port']}")
    started = time.monotonic()
    try:
        run(cases, limited(client), out, model=args.model, mode=args.mode, progress=True)
    except ProviderError as exc:
        print(f"STOPPED: {exc}\nRerun the same command to resume.")
        sys.exit(2)
    print(f"{args.model} {args.mode} {' '.join(args.group)}: {len(cases)} cases, "
          f"{client.calls_made} new calls, {time.monotonic() - started:.0f} s", flush=True)


if __name__ == "__main__":
    main()
