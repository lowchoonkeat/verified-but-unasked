"""Hybrid (A4) and LLM-only (A3I-0) with a local model, per LOCAL_SYSTEMS_PLAN.md.

A4-typed is the exploratory variant of LOCAL_HYBRID_TYPED_PLAN.md: the same A4Adapter, but the model
decodes value_json as a typed value and the client encodes it as the string the repo's code expects.

    python local_server.py start --model qwen3-8b --ctx 16384
    python run_local_systems.py --model qwen3-8b --system A4 A3I-0 --packs dev-v4 --limit 6

The repo's A4Adapter and A3I0Adapter run unchanged. In this process only, their Gemini client is
replaced by one that calls the local llama-server, and the free-tier pacing is switched off.
A transport failure aborts the whole run and saves nothing for that case.

llama-server does not enforce tool_choice="required", so A3I-0 is sent as a completion: the model's own
chat template with the tool (/apply-template), then the opening of the tool call up to "arguments": , and
/completion constrained to the tool's parameter schema (LOCAL_SYSTEMS_PLAN.md, Deviations).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import sfcommon
from sfcommon import RESULTS, append_jsonl, read_jsonl, write_json, write_jsonl

import local_server
from local_client import MAX_ATTEMPTS, LocalJSON, convert_schema, sampling_params
from run_local import current_server, tally

from engine.pipeline import StatelessIARSEngine
from evaluation import adapter as repo
from evaluation.LLM_only_config import A3I0_RESPONSE_SCHEMA, DEFAULT_A3I0_CONFIG
from evaluation.runner import _run_one
from evaluation.scoring import ConditionPrediction, score_case

OUT = RESULTS / "local_systems"
SYSTEMS = ("A4", "A3I-0", "A4-typed")
PACKS = ("dev-v4", "test-v4", "real-v2")
CONTEXT = 16384
MAX_TOKENS = {"A4": 2048, "A3I-0": 4096, "A4-typed": 2048}
TIMEOUT = 900.0  # one HTTP request
# only the time limits differ from the repo's configs
# how each model's own chat template writes a tool call, up to the arguments
OPENINGS = {"qwen3-8b": '<tool_call>\n{{"name": "{name}", "arguments": ',
            "mistral-nemo-12b": '[TOOL_CALLS][{{"name": "{name}", "arguments": '}
CONNECTION = "apply-template + tool-call opening + /completion with json_schema"
LIMITS = {"A4": {"per_attempt_timeout_seconds": 900.0, "total_budget_seconds": 3600.0},
          "A3I-0": {"deadline_seconds": 3600}}
LIMITS["A4-typed"] = LIMITS["A4"]


def typed_schema() -> dict:
    """A4's answer schema with one branch per field, so value_json is a value and not a string."""
    service = {"type": "string", "enum": ["Hair", "Nail", "Facial", "Badminton", "Gym", "Swimming"]}
    hhmm = {"type": "string", "pattern": "^[0-2][0-9]:[0-5][0-9]$"}

    def obj(properties: dict) -> dict:
        return {"type": "object", "properties": properties, "required": list(properties),
                "additionalProperties": False}

    values = {
        "services": {"type": "array", "items": service},
        "date": {"type": "string", "pattern": "^[0-9]{4}-[0-9]{2}-[0-9]{2}$"},
        "time": {"anyOf": [obj({"start": hhmm, "end": hhmm}), obj({"start": hhmm}), obj({"end": hhmm})]},
        "order": {"type": "array", "items": service, "minItems": 2},
        "budget": {"type": "number"},
        "distance": {"type": "number"},
    }
    branches = [obj({"field": {"type": "string", "enum": [name]}, "value_json": value,
                     "source_quote": {"type": "string"}}) for name, value in values.items()]
    return {"type": "object", "required": ["proposals"],
            "properties": {"proposals": {"type": "array", "items": {"anyOf": branches}}}}


def encode_values(content: str) -> str:
    """value_json back to a JSON string. Anything that is not a complete answer stays as written."""
    try:
        data = json.loads(content)
        for proposal in data["proposals"]:
            proposal["value_json"] = json.dumps(proposal["value_json"], ensure_ascii=False)
    except (ValueError, KeyError, TypeError):
        return content
    return json.dumps(data, ensure_ascii=False)


class LocalTransportError(BaseException):
    """Not an Exception on purpose: no handler in the repo's adapters or runner can swallow it."""


class LocalGemini:
    """The part of google.genai.Client that the two adapters use."""

    def __init__(self, journal_path: Path, *, model: str, gguf_sha256: str, system: str,
                 base_url: str, backoff: float = 2.0) -> None:
        self.store = LocalJSON(journal_path, model=model, gguf_sha256=gguf_sha256, base_url=base_url,
                               timeout=TIMEOUT, backoff=backoff)
        self.model, self.sha, self.system = model, gguf_sha256, system
        self.params = {**sampling_params(model, 0.0, 0), "max_tokens": MAX_TOKENS[system]}
        self.models = self
        self.current = threading.local()  # .case_id and .calls of the case this thread runs
        self.fatal = threading.Event()

    def start_case(self, case_id: str) -> None:
        self.current.case_id, self.current.calls = case_id, []

    def _fail(self, message: str):
        self.fatal.set()
        raise LocalTransportError(f"{self.system} {getattr(self.current, 'case_id', '?')}: {message}")

    def _post(self, path: str, data: bytes) -> dict:
        request = urllib.request.Request(self.store.base_url + path, data=data,
                                         headers={"Content-Type": "application/json"})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # loopback, never a proxy
        with opener.open(request, timeout=self.store.timeout) as response:
            return json.loads(response.read().decode("utf-8"))

    def _request(self, path: str, body: dict) -> dict:
        """POST with retries; only an unparseable tool call comes back as {'bad_output': ...}."""
        data = json.dumps(body).encode("utf-8")
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                return self._post(path, data)
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", "replace")[:1000]
                # llama-server answers 500 when it cannot parse what the model wrote
                if exc.code == 500 and "parse" in detail.lower():
                    return {"bad_output": detail}
                error, retry = f"HTTP {exc.code}: {detail}", exc.code >= 500
            except Exception as exc:
                error, retry = f"{type(exc).__name__}: {exc}", True
            if not retry or attempt == MAX_ATTEMPTS:
                self._fail(error)
            time.sleep(self.store.backoff * attempt)

    def body(self, contents: str, config) -> dict:
        body = {"model": self.model,
                "messages": [{"role": "system", "content": config.system_instruction},
                             {"role": "user", "content": contents}],
                "stream": False, **self.params}
        if self.system.startswith("A4"):
            schema = typed_schema() if self.system == "A4-typed" else convert_schema(repo.A4_FALLBACK_SCHEMA)
            body["response_format"] = {"type": "json_schema", "json_schema": {
                "name": "answer", "strict": True, "schema": schema}}
        else:
            declaration = config.tools[0].function_declarations[0]
            body["tools"] = [{"type": "function", "function": {
                "name": declaration.name, "description": declaration.description,
                "parameters": convert_schema(A3I0_RESPONSE_SCHEMA)}}]
        return body

    def tool_prompt(self, body: dict) -> tuple[list[int], str]:
        """Token ids of the rendered chat template plus the opening of the tool call, and that opening."""
        template = {k: body[k] for k in ("model", "messages", "tools", "chat_template_kwargs") if k in body}
        name = body["tools"][0]["function"]["name"]
        opening = OPENINGS[self.model].format(name=name)
        prompt = self._request("/apply-template", template)["prompt"] + opening
        # /apply-template leaves BOS out; add_special adds it for a model that uses one, as the chat endpoint does
        tokens = self._request("/tokenize", {"content": prompt, "add_special": True, "parse_special": True})
        return tokens["tokens"], opening

    def _complete(self, body: dict) -> dict:
        """/completion for a forced tool call, returned in the shape of a chat reply."""
        ids, _ = self.tool_prompt(body)
        params = {k: v for k, v in self.params.items() if k not in ("max_tokens", "chat_template_kwargs")}
        reply = self._request("/completion", {
            "prompt": ids, "n_predict": self.params["max_tokens"], "stream": False, **params,
            "json_schema": body["tools"][0]["function"]["parameters"]})
        if "bad_output" in reply:
            return reply
        stop = reply["stop_type"]
        return {"choices": [{"message": {"content": reply["content"]},
                             "finish_reason": "length" if stop == "limit" else stop}],
                "usage": {"prompt_tokens": reply["tokens_evaluated"], "completion_tokens": reply["tokens_predicted"]}}

    def generate_content(self, *, model: str, contents: str, config):
        try:
            return self._generate(contents, config)
        except Exception as exc:  # a fault of this client must not be recorded as the model's result
            self._fail(f"client fault {type(exc).__name__}: {exc}")

    def _generate(self, contents: str, config):
        body = self.body(contents, config)
        forced = self.system == "A3I-0"
        blob = [self.sha, CONNECTION, OPENINGS[self.model], body] if forced else [self.sha, body]
        key = hashlib.sha256(json.dumps(blob).encode("utf-8")).hexdigest()
        row = self.store.cache.get(key)
        cached = row is not None
        if row is None:
            started = time.monotonic()
            reply = self._complete(body) if forced else self._request("/v1/chat/completions", body)
            if "bad_output" in reply:
                choice, used = {"message": {"content": reply["bad_output"]}, "finish_reason": "parse_error"}, {}
            else:
                choice, used = reply["choices"][0], reply.get("usage") or {}
            row = {"key": key, "status": "ok", "system": self.system, "case_id": self.current.case_id,
                   "content": choice["message"].get("content"),
                   "tool_calls": choice["message"].get("tool_calls"),
                   "finish_reason": choice.get("finish_reason"),
                   "usage": {"prompt_tokens": used.get("prompt_tokens"),
                             "output_tokens": used.get("completion_tokens")},
                   "seconds": round(time.monotonic() - started, 3),
                   "timestamp_utc": datetime.now(timezone.utc).isoformat()}
            if self.system == "A4-typed":
                row["converted"] = encode_values(row["content"] or "")
            self.store._record(row)
            self.store.cache[key] = row
        self.current.calls.append({"key": key, "cached": cached, "finish_reason": row["finish_reason"],
                                   "seconds": row["seconds"], **row["usage"]})
        calls = []
        for call in row.get("tool_calls") or []:
            try:
                function = call["function"]
                args = function["arguments"]
                args = json.loads(args) if isinstance(args, str) else args
                if isinstance(args, dict):
                    calls.append(SimpleNamespace(name=function["name"], args=args))
            except (ValueError, KeyError, TypeError):
                continue  # unreadable call: the adapter's own validation fails and retries
        if forced:  # the answer is the arguments themselves; cut-off JSON means no call
            try:
                args = json.loads(row.get("content") or "")
            except ValueError:
                args = None
            if isinstance(args, dict):
                calls.append(SimpleNamespace(name=repo.A3I0_TOOL_NAME, args=args))
        usage = SimpleNamespace(prompt_token_count=row["usage"]["prompt_tokens"],
                                candidates_token_count=row["usage"]["output_tokens"], thoughts_token_count=None)
        text = row["converted"] if self.system == "A4-typed" else row.get("content") or ""
        return SimpleNamespace(text=text, function_calls=calls, usage_metadata=usage)

    def count_tokens(self, *, model: str, contents: str):
        try:
            reply = self._request("/tokenize", {"content": contents, "add_special": False})
            return SimpleNamespace(total_tokens=len(reply["tokens"]))
        except Exception as exc:
            self._fail(f"client fault {type(exc).__name__}: {exc}")


@contextmanager
def patched(client):
    """Point the repo's adapter module at the local client, in this process only."""
    saved = repo._make_genai_client, repo._pace_genai_call
    repo._make_genai_client = lambda api_key, timeout_seconds: client
    repo._pace_genai_call = lambda *a, **k: None
    try:
        yield
    finally:
        repo._make_genai_client, repo._pace_genai_call = saved


class Journal(repo.AttemptJournal):
    def __init__(self, path, client) -> None:
        super().__init__(path)
        self.client, self.lock = client, threading.Lock()

    def record(self, entry) -> None:
        with self.lock:
            super().record(entry)
        # in a local run these can only come from a fault in the connection
        if entry.get("status") in ("provider_error", "timeout", "unavailable", "budget_exhausted"):
            self.client._fail(f"{entry.get('status')}: {entry.get('error')}")


def build_adapter(system: str, journal, engine=None):
    if system.startswith("A4"):
        return repo.A4Adapter(engine or StatelessIARSEngine(), journal=journal,
                              fallback_config=replace(repo.A4FallbackConfig(), **LIMITS["A4"]))
    return repo.A3I0Adapter(journal=journal, config=replace(DEFAULT_A3I0_CONFIG, **LIMITS["A3I-0"]))


def _sha(data) -> str:
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode("utf-8")).hexdigest()


def build_manifest(model: str, system: str, pack: str, server: dict, limit) -> dict:
    inputs, _, _, split = sfcommon.load_pack(pack)
    hybrid = system.startswith("A4")
    engine = StatelessIARSEngine() if hybrid else None
    original = (repo.A4Adapter(engine, journal=None) if hybrid else repo.A3I0Adapter(journal=None))
    if hybrid:
        prompt, schema = repo.A4_FALLBACK_SYSTEM_PROMPT, repo.A4_FALLBACK_SCHEMA
    else:
        prompt, schema = DEFAULT_A3I0_CONFIG.system_prompt, A3I0_RESPONSE_SCHEMA
    extra = {} if hybrid else {"connection": CONNECTION, "tool_call_opening": OPENINGS[model]}
    if system == "A4-typed":
        extra = {"schema_sent": typed_schema(),
                 "typed_plan_sha256": _sha((sfcommon.HERE / "LOCAL_HYBRID_TYPED_PLAN.md").read_bytes())}
    manifest = {
        "model": model, "system": system, "pack": pack, "split": split, "limit": limit,
        "n_cases": len(inputs[:limit]),
        "gguf_sha256": server["sha256"], "llama_cpp_build": server.get("build_info"),
        "ctx_per_slot": server["ctx_per_slot"],
        "server": {k: server.get(k) for k in ("cmd", "slots", "n_ctx_per_slot")},
        "sampling": {**sampling_params(model, 0.0, 0), "max_tokens": MAX_TOKENS[system]},
        "pack_sha256": _sha(Path(sfcommon.PACKS[pack][0]).read_bytes()),
        "system_prompt_sha256": _sha(prompt), "schema_sha256": _sha(json.dumps(schema)),
        "schema_sent_sha256": _sha(json.dumps(convert_schema(schema))),
        "adapter_config_hash_repo": original.config_hash(),
        "adapter_config_hash_run": build_adapter(system, None, engine).config_hash(),
        "relaxed_limits": LIMITS[system],
        "plan_sha256": _sha((sfcommon.HERE / "LOCAL_SYSTEMS_PLAN.md").read_bytes()),
    }
    if system == "A4-typed":
        manifest["schema_sent_sha256"] = _sha(json.dumps(typed_schema()))
    return {**manifest, **extra}


def summarise(records: list[dict], preds: list[dict], calls: dict[str, list[dict]]) -> dict:
    flat = [c for cid in (p["case_id"] for p in preds) for c in calls.get(cid, [])]
    seconds = sorted(sum(c["seconds"] for c in calls.get(p["case_id"], [])) for p in preds)
    return {
        **tally(records),
        "universe_truncated": sum(p["universe_status"] == "universe_truncated" for p in preds),
        "statuses": dict(Counter(p["status"] for p in preds)),
        "cases_with_model_call": sum(bool(calls.get(p["case_id"])) for p in preds),
        "model_calls": len(flat),
        "finish_reasons": dict(Counter(str(c["finish_reason"]) for c in flat)),
        "seconds_per_case": {"mean": round(sum(seconds) / len(seconds), 2),
                             "median": seconds[len(seconds) // 2], "max": round(seconds[-1], 2)},
        "tokens": {k: {"total": sum(c.get(k) or 0 for c in flat), "max": max((c.get(k) or 0 for c in flat), default=0)}
                   for k in ("prompt_tokens", "output_tokens")},
    }


def run_one(*, model: str, system: str, pack: str, server: dict, limit: int | None = None,
            workers: int | None = None, backoff: float = 2.0) -> dict:
    if limit is not None and pack != "dev-v4":
        raise SystemExit("--limit is only for dev-v4")
    if server["ctx_per_slot"] < CONTEXT:
        raise SystemExit(f"the server gives {server['ctx_per_slot']} tokens per slot; restart it with --ctx {CONTEXT}")
    # the engine uses Z3, so Hybrid runs on one thread
    workers = 1 if system.startswith("A4") else min(workers or server["slots"], server["slots"])
    inputs, refs, _, split = sfcommon.load_pack(pack)
    inputs = inputs[:limit]
    out = OUT / model / system / ("dev_trial" if limit is not None else pack)
    manifest = build_manifest(model, system, pack, server, limit)
    path = out / "manifest.json"
    if path.exists():
        saved = json.loads(path.read_text(encoding="utf-8"))
        differs = [k for k in manifest if k != "server" and saved.get(k) != manifest[k]]
        if differs:
            raise SystemExit(f"{out} holds a run that differs in {', '.join(differs)}; move it before running")
        manifest["created_utc"] = saved["created_utc"]
    else:
        manifest["created_utc"] = datetime.now(timezone.utc).isoformat()
    write_json(path, manifest)
    (out / "summary.json").unlink(missing_ok=True)  # exists only for a complete run

    client = LocalGemini(out / "calls.jsonl", model=model, gguf_sha256=server["sha256"], system=system,
                         base_url=f"http://127.0.0.1:{server['port']}", backoff=backoff)
    adapter = build_adapter(system, Journal(out / "model_attempts.jsonl", client))
    done = {p["case_id"] for p in read_jsonl(out / "predictions.jsonl")}
    lock = threading.Lock()

    def one(case) -> None:
        if client.fatal.is_set():
            return
        client.start_case(case.case_id)
        pred = _run_one(adapter, case, {})  # the repo's handling of adapter exceptions
        with lock:
            append_jsonl(out / "case_calls.jsonl", {"case_id": case.case_id, "calls": client.current.calls})
            append_jsonl(out / "predictions.jsonl", pred.to_dict())
        print(f"  {system} {case.case_id}: {pred.status}, {len(client.current.calls)} call(s), "
              f"{sum(c['seconds'] for c in client.current.calls):.1f} s", flush=True)

    todo = [c for c in inputs if c.case_id not in done]
    with patched(client):
        if workers == 1:
            for case in todo:
                one(case)
        else:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = [pool.submit(one, case) for case in todo]
                try:
                    for future in futures:
                        future.result()
                except BaseException:
                    client.fatal.set()
                    pool.shutdown(cancel_futures=True)
                    raise

    by_id = {p["case_id"]: p for p in read_jsonl(out / "predictions.jsonl")}
    preds = [by_id[c.case_id] for c in inputs]
    calls = {r["case_id"]: r["calls"] for r in read_jsonl(out / "case_calls.jsonl")}
    records = [score_case(refs[p["case_id"]], ConditionPrediction.from_dict(p), split=split) for p in preds]
    write_jsonl(out / "case_scores.jsonl", records)
    summary = {"model": model, "system": system, "pack": pack, "limit": limit, "workers": workers,
               **summarise(records, preds, calls)}
    write_json(out / "summary.json", summary)
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", choices=sorted(local_server.MODELS), required=True)
    ap.add_argument("--system", nargs="+", choices=SYSTEMS, required=True)
    ap.add_argument("--packs", nargs="+", choices=PACKS, required=True)
    ap.add_argument("--limit", type=int, default=None, help="trial on the first N dev-v4 cases")
    ap.add_argument("--workers", type=int, default=None, help="A3I-0 only; at most the server's slots")
    args = ap.parse_args()
    if args.limit is not None and (args.packs != ["dev-v4"] or args.limit < 1):
        ap.error("--limit needs a positive number and --packs dev-v4")
    server = current_server(args.model)
    for pack in args.packs:
        for system in args.system:
            started = time.monotonic()
            try:
                summary = run_one(model=args.model, system=system, pack=pack, server=server,
                                  limit=args.limit, workers=args.workers)
            except LocalTransportError as exc:
                print(f"STOPPED, nothing saved for this case: {exc}\nRerun the same command to resume.")
                sys.exit(2)
            print(json.dumps({**summary, "wall_seconds": round(time.monotonic() - started, 1)}), flush=True)


if __name__ == "__main__":
    main()
