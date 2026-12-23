"""Formalizer (B) and Formalizer+Stop (B-ask) with a local model, per MULTIMODEL_PLAN.md.

    python local_server.py start --model qwen3-8b
    python run_local.py --model qwen3-8b --packs dev-v4 --conditions B B-ask
    python run_local.py --model qwen3-8b --packs test-v4 real-v2 --conditions B B-ask --temperature 0.7 --seeds 1 2 3 4 5

Adapters, prompts, schemas and scorer are the repo's, unchanged; only the model client differs.
Model calls run on --workers threads and are journalled in calls.jsonl. The adapters then run
one case at a time on those journalled answers (Z3 is not used from several threads).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import sfcommon
from sfcommon import RESULTS, read_jsonl, write_json, write_jsonl

import llm_formaliser
import llm_formaliser_ask
import local_server
from local_client import LocalJSON, ProviderError, convert_schema, sampling_params

from evaluation.scoring import aggregate_stratum, score_case

LOCAL_RESULTS = RESULTS / "local"
CONDITIONS = {
    "B": (llm_formaliser.FormaliserAdapter, llm_formaliser.SYSTEM, llm_formaliser.SCHEMA),
    "B-ask": (llm_formaliser_ask.AskAdapter, llm_formaliser_ask.SYSTEM, llm_formaliser_ask.SCHEMA),
}
PACKS = ("dev-v4", "test-v4", "real-v2")


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def run_dir(model: str, condition: str, pack: str, temperature: float, seed: int) -> Path:
    return LOCAL_RESULTS / model / condition / pack / f"t{temperature:g}_s{seed}"


def tally(records: list[dict]) -> dict:
    clear = [r for r in records if not r["strata"]["is_ambiguous"]]
    unclear = [r for r in records if r["strata"]["is_ambiguous"]]
    return {
        "n": len(records), "n_clear": len(clear), "n_unclear": len(unclear),
        "correct": sum(r["end_to_end"]["strict_correct"] for r in clear),
        "false_stops": sum(r["selective_risk"]["false_abstention"] is True for r in clear),
        "correct_stops": sum(r["selective_risk"]["safe_abstention"] is True for r in unclear),
        "technical_failures": sum(r["outcome"] == "technical_failure" for r in records),
    }


def run_one(*, model: str, condition: str, pack: str, temperature: float, seed: int, workers: int,
            server: dict, client_factory=LocalJSON) -> dict:
    adapter_cls, system, schema = CONDITIONS[condition]
    inputs, refs, _, split = sfcommon.load_pack(pack)
    out = run_dir(model, condition, pack, temperature, seed)
    manifest = {
        "model": model, "model_file": server["file"], "quantization": server["quantization"],
        "gguf_sha256": server["sha256"], "llama_cpp_build": server.get("build_info"),
        "server": {k: server.get(k) for k in ("cmd", "slots", "ctx_per_slot", "n_ctx_per_slot")},
        "sampling": sampling_params(model, temperature, seed), "workers": workers,
        "condition": condition, "adapter_config_id": adapter_cls.config_id, "pack": pack, "split": split,
        "n_cases": len(inputs),
        "pack_sha256": hashlib.sha256(Path(sfcommon.PACKS[pack][0]).read_bytes()).hexdigest(),
        "system_sha256": _sha(system), "schema_sha256": _sha(json.dumps(schema)),
        "schema_sent_sha256": _sha(json.dumps(convert_schema(schema))),
        "plan_sha256": hashlib.sha256((sfcommon.HERE / "MULTIMODEL_PLAN.md").read_bytes()).hexdigest(),
    }
    path = out / "manifest.json"
    if path.exists():
        saved = json.loads(path.read_text(encoding="utf-8"))
        # things that can change the answers or what they mean; plan_sha256 may move with dated deviations
        fixed = ("model", "gguf_sha256", "llama_cpp_build", "sampling", "condition", "pack_sha256",
                 "system_sha256", "schema_sha256")
        differs = [k for k in fixed if saved.get(k) != manifest.get(k)]
        if differs:
            raise SystemExit(f"{out} holds a run that differs in {', '.join(differs)}; move it before running")
        manifest["created_utc"] = saved["created_utc"]
    else:
        manifest["created_utc"] = datetime.now(timezone.utc).isoformat()
    write_json(path, manifest)
    (out / "summary.json").unlink(missing_ok=True)  # exists only for a complete run

    client = client_factory(out / "calls.jsonl", model=model, gguf_sha256=server["sha256"],
                            temperature=temperature, seed=seed,
                            base_url=f"http://127.0.0.1:{server['port']}")
    started = time.monotonic()

    def fetch(case) -> None:
        client(system, llm_formaliser_ask.user_prompt(case), schema,
               tag={"condition": condition, "case_id": case.case_id})

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(fetch, case) for case in inputs]
        try:
            for future in futures:
                future.result()
        except ProviderError:
            pool.shutdown(cancel_futures=True)
            raise
    wall = time.monotonic() - started
    new_calls = client.calls_made

    adapter = adapter_cls(client)
    preds = [adapter.run_case(case) for case in inputs]
    if client.calls_made != new_calls:
        raise RuntimeError("the adapter's prompt differs from the one fetched")
    records = [score_case(refs[p.case_id], p, split=split) for p in preds]
    write_jsonl(out / "predictions.jsonl", [p.to_dict() for p in preds])
    write_jsonl(out / "case_scores.jsonl", records)

    rows = {r["key"]: r for r in read_jsonl(out / "calls.jsonl") if r.get("status") == "ok"}
    keys = [client.key(system, llm_formaliser_ask.user_prompt(c), schema) for c in inputs]
    calls = [rows[k] for k in keys]
    seconds = sorted(r["seconds"] for r in calls)
    summary = {
        "model": model, "condition": condition, "pack": pack, "temperature": temperature, "seed": seed,
        **tally(records),
        "valid_json": sum(r["data"] is not None for r in calls),
        "finish_reasons": dict(Counter(str(r["finish_reason"]) for r in calls)),
        "calls_with_reasoning_content": sum(bool(r.get("reasoning_content")) for r in calls),
        "seconds_per_call": {"mean": round(sum(seconds) / len(seconds), 2),
                             "median": seconds[len(seconds) // 2], "max": seconds[-1]},
        "new_calls_this_invocation": new_calls, "wall_seconds_this_invocation": round(wall, 1),
        "tokens": {k: sum(r["usage"].get(k) or 0 for r in calls) for k in ("prompt_tokens", "output_tokens")},
        "z3_engine_sat_agree": f"{sum(c['agrees_with_engine'] for c in adapter.checks)}/{len(adapter.checks)}",
        "outcomes": aggregate_stratum(records)["outcome_counts"],
    }
    write_json(out / "summary.json", summary)
    return summary


def current_server(model: str) -> dict:
    state = local_server.read_state()
    if not local_server.is_ours(state) or state["model"] != model:
        raise SystemExit(f"start the server first: python local_server.py start --model {model}")
    served = Path(local_server.http_json("/props", state["port"]).get("model_path") or "").name
    if served != state["file"]:
        raise SystemExit(f"the server on port {state['port']} serves {served!r}, expected {state['file']!r}")
    return state


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", choices=sorted(local_server.MODELS), required=True)
    ap.add_argument("--packs", nargs="+", choices=PACKS, required=True)
    ap.add_argument("--conditions", nargs="+", choices=sorted(CONDITIONS), default=["B", "B-ask"])
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--seeds", nargs="+", type=int, default=None, help="default: 0 at temperature 0")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    seeds = args.seeds if args.seeds is not None else [0]
    if args.temperature > 0 and args.seeds is None:
        sys.exit("give --seeds for a temperature above 0")
    server = current_server(args.model)
    for seed in seeds:
        for pack in args.packs:
            for condition in args.conditions:
                try:
                    s = run_one(model=args.model, condition=condition, pack=pack, temperature=args.temperature,
                                seed=seed, workers=args.workers, server=server)
                except ProviderError as exc:
                    print(f"STOPPED in {condition} {pack} seed {seed}: {exc}\nRerun the same command to resume.")
                    sys.exit(2)
                print(f"{args.model} {condition:6} {pack:8} t{args.temperature:g} s{seed}: "
                      f"correct {s['correct']}/{s['n_clear']}, false stops {s['false_stops']}, "
                      f"correct stops {s['correct_stops']}/{s['n_unclear']}, valid JSON {s['valid_json']}/{s['n']}, "
                      f"{s['seconds_per_call']['mean']} s/call, wall {s['wall_seconds_this_invocation']} s", flush=True)


if __name__ == "__main__":
    main()
