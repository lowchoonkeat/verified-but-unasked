"""JSON calls to a local llama-server, with the call signature of llm_client.GeminiJSON.

Every finished call is one JSONL row keyed by a hash of (model file, sampling parameters, system
prompt, schema, user prompt). A rerun replays finished rows instead of calling again, so an
unreadable answer is never asked twice. Only transport errors (server not reachable, timeout,
HTTP 5xx) are retried. Standard library only.
"""

from __future__ import annotations

import copy
import hashlib
import http.client
import json
import os
import socket
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MAX_TOKENS = 2048
MAX_ATTEMPTS = 3


class ProviderError(RuntimeError):
    """The call failed; nothing is cached for it, so a rerun tries again."""


def convert_schema(schema: Any) -> Any:
    """Gemini's ``nullable: true`` -> a JSON Schema union with null. Key order is kept."""
    if isinstance(schema, list):
        return [convert_schema(v) for v in schema]
    if not isinstance(schema, dict):
        return copy.deepcopy(schema)
    out: dict[str, Any] = {}
    for key, value in schema.items():
        if key == "nullable":
            continue
        if key == "properties":  # names are data: a property may be called "nullable"
            out[key] = {name: convert_schema(sub) for name, sub in value.items()}
        else:
            out[key] = convert_schema(value)
    if schema.get("nullable") is True:
        return {"anyOf": [out, {"type": "null"}]}
    return out


def sampling_params(model: str, temperature: float, seed: int) -> dict[str, Any]:
    """Every request field that can change the output, apart from the prompts and the schema."""
    params: dict[str, Any] = {
        "temperature": float(temperature), "seed": int(seed), "max_tokens": MAX_TOKENS,
        # no effect at temperature 0; at temperature > 0 this is plain temperature sampling
        "top_p": 1.0, "top_k": 0, "min_p": 0.0, "repeat_penalty": 1.0,
        "cache_prompt": False,  # no reuse of an earlier request's KV cache
    }
    if model.lower().startswith("qwen3"):
        params["chat_template_kwargs"] = {"enable_thinking": False}
    return params


def parse_content(content: Any, schema: dict) -> dict | None:
    """The answer as an object with every required key, else None (a technical failure)."""
    try:
        data = json.loads(content)
    except (TypeError, ValueError):
        return None
    if not isinstance(data, dict) or any(k not in data for k in schema.get("required", ())):
        return None
    return data


class LocalJSON:
    """``client(system, prompt, schema, tag=...)`` -> {'data', 'usage', 'cached'}. Thread safe."""

    def __init__(self, journal_path: Path, *, model: str, gguf_sha256: str, temperature: float = 0.0,
                 seed: int = 0, base_url: str = "http://127.0.0.1:8077", timeout: float = 600.0,
                 backoff: float = 2.0) -> None:
        self.path = Path(journal_path)
        self.model, self.gguf_sha256 = model, gguf_sha256
        self.params = sampling_params(model, temperature, seed)
        self.base_url, self.timeout, self.backoff = base_url.rstrip("/"), timeout, backoff
        self._lock = threading.Lock()
        self.cache = {r["key"]: r for r in self._rows() if r.get("status") == "ok"}
        self.calls_made = 0

    def _rows(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        rows = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:  # a line cut off by a hard stop: that call is simply made again
                continue
        return rows

    def _record(self, row: dict[str, Any]) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            text = json.dumps(row) + "\n"
            if self.path.exists() and self.path.stat().st_size:
                with self.path.open("rb") as fh:
                    fh.seek(-1, os.SEEK_END)
                    if fh.read(1) != b"\n":
                        text = "\n" + text
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(text)
                fh.flush()
                os.fsync(fh.fileno())

    def key(self, system: str, prompt: str, schema: dict) -> str:
        # no sort_keys on the schema: property order steers the constrained output
        blob = json.dumps([self.model, self.gguf_sha256, sorted(self.params.items()), system,
                           convert_schema(schema), prompt])
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()

    def request_body(self, system: str, prompt: str, schema: dict) -> dict[str, Any]:
        return {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            "response_format": {"type": "json_schema", "json_schema": {
                "name": "answer", "strict": True, "schema": convert_schema(schema)}},
            "stream": False, **self.params,
        }

    def _post(self, body: bytes) -> dict[str, Any]:
        request = urllib.request.Request(self.base_url + "/v1/chat/completions", data=body,
                                         headers={"Content-Type": "application/json"})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # loopback, never a proxy
        with opener.open(request, timeout=self.timeout) as response:
            return json.loads(response.read().decode("utf-8"))

    def __call__(self, system: str, prompt: str, schema: dict, *, tag: dict) -> dict[str, Any]:
        key = self.key(system, prompt, schema)
        if key in self.cache:
            row = self.cache[key]
            return {"data": row["data"], "usage": row["usage"], "cached": True}
        body = json.dumps(self.request_body(system, prompt, schema)).encode("utf-8")
        base = {**tag, "key": key, "model": self.model}
        for attempt in range(1, MAX_ATTEMPTS + 1):
            started = time.monotonic()
            with self._lock:
                self.calls_made += 1
            try:
                reply = self._post(body)
                choice = reply["choices"][0]
                content = choice["message"].get("content")
                break
            except urllib.error.HTTPError as exc:  # before URLError, its parent class
                detail = exc.read().decode("utf-8", "replace")[:500]
                error, retry = f"HTTP {exc.code}: {detail}", exc.code >= 500
            except (urllib.error.URLError, http.client.HTTPException, ConnectionError, TimeoutError,
                    socket.timeout) as exc:
                error, retry = f"{type(exc).__name__}: {exc}", True
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                error, retry = f"malformed server reply: {type(exc).__name__}: {exc}", False
            self._record({**base, "attempt": attempt, "status": "provider_error", "error": error})
            if not retry or attempt == MAX_ATTEMPTS:
                raise ProviderError(error)
            time.sleep(self.backoff * attempt)
        used = reply.get("usage") or {}
        usage = {"prompt_tokens": used.get("prompt_tokens"), "output_tokens": used.get("completion_tokens"),
                 "thinking_tokens": None}
        row = {**base, "attempt": attempt, "status": "ok", "data": parse_content(content, schema),
               "content": content, "reasoning_content": choice["message"].get("reasoning_content"),
               "finish_reason": choice.get("finish_reason"), "usage": usage,
               "seconds": round(time.monotonic() - started, 3), "timings": reply.get("timings"),
               "timestamp_utc": datetime.now(timezone.utc).isoformat()}
        self._record(row)
        with self._lock:
            self.cache[key] = row
        return {"data": row["data"], "usage": usage, "cached": False}
