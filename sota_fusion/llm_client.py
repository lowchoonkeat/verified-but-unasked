"""Gemini JSON calls with the repo's A4 model settings, pacing and retry; journalled and resumable.

Every call is one JSONL row keyed by a hash of (model settings, system prompt, schema, user
prompt). A rerun replays successful rows instead of calling again (temperature 0).
"""

from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import sfcommon
from evaluation.adapter import (A4FallbackConfig, AttemptJournal, _call_with_transient_retry, _make_genai_client,
                                _pace_genai_call, _raise_if_quota_exhausted)
from evaluation.runner import GeminiQuotaExhausted  # noqa: F401  (re-exported)

CONFIG = A4FallbackConfig()


class ProviderError(RuntimeError):
    """The call failed after retries; the case is not saved, so a rerun tries again."""


class GeminiJSON:
    def __init__(self, journal_path: Path) -> None:
        self.path = Path(journal_path)
        self.journal = AttemptJournal(self.path)
        self.cache = {r["key"]: r for r in sfcommon.read_jsonl(self.path) if r.get("status") == "ok"}
        self.calls_made = 0
        self._client = None

    def __call__(self, system: str, prompt: str, schema: dict, *, tag: dict) -> dict[str, Any]:
        """{'data': parsed JSON or None, 'usage': tokens, 'cached': bool}."""
        key = hashlib.sha256(json.dumps([CONFIG.model, CONFIG.temperature, CONFIG.thinking_level,
                                         CONFIG.max_output_tokens, system, schema, prompt],
                                        sort_keys=True).encode()).hexdigest()
        if key in self.cache:
            row = self.cache[key]
            return {"data": row["data"], "usage": row["usage"], "cached": True}
        from google.genai import types

        if self._client is None:
            sfcommon.load_env()
            self._client = _make_genai_client(None, CONFIG.total_budget_seconds)
        config = types.GenerateContentConfig(
            system_instruction=system, temperature=CONFIG.temperature, max_output_tokens=CONFIG.max_output_tokens,
            response_mime_type="application/json", response_schema=schema,
            thinking_config=types.ThinkingConfig(thinking_level=CONFIG.thinking_level.upper()),
            http_options=types.HttpOptions(timeout=int(CONFIG.per_attempt_timeout_seconds * 1000)))
        deadline = time.monotonic() + CONFIG.total_budget_seconds
        base = {"condition": tag.get("condition"), "case_id": tag.get("case_id"), "key": key,
                "model": CONFIG.model, **tag}

        def generate():
            _pace_genai_call()
            self.calls_made += 1
            return self._client.models.generate_content(model=CONFIG.model, contents=prompt, config=config)

        error = None
        for attempt in range(1, CONFIG.max_attempts + 1):
            try:
                response, retries = _call_with_transient_retry(
                    generate, deadline_monotonic=deadline, max_transport_retries=CONFIG.max_transport_retries,
                    base_delay_seconds=CONFIG.transport_retry_base_delay_seconds,
                    max_delay_seconds=CONFIG.transport_retry_max_delay_seconds)
            except Exception as exc:  # noqa: BLE001
                if isinstance(exc, (AttributeError, TypeError, NameError)):
                    raise
                _raise_if_quota_exhausted(exc, self.journal, {**base, "attempt": attempt})
                error = f"{type(exc).__name__}: {exc}"
                self.journal.record({**base, "attempt": attempt, "status": "provider_error", "error": error})
                continue
            meta = getattr(response, "usage_metadata", None)
            usage = {"prompt_tokens": getattr(meta, "prompt_token_count", None),
                     "output_tokens": getattr(meta, "candidates_token_count", None),
                     "thinking_tokens": getattr(meta, "thoughts_token_count", None)}
            try:
                data = json.loads(response.text or "")
            except (json.JSONDecodeError, ValueError):
                data = None
            row = {**base, "attempt": attempt, "status": "ok", "transport_retries": retries, "usage": usage,
                   "prompt": prompt, "data": data, "timestamp_utc": datetime.now(timezone.utc).isoformat()}
            self.journal.record(row)
            self.cache[key] = row
            return {"data": data, "usage": usage, "cached": False}
        raise ProviderError(error or "no reply")
