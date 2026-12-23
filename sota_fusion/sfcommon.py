"""Shared plumbing: read-only access to the repo, pack loading, intent conversion, JSONL."""

from __future__ import annotations

import json
import os
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping

sys.dont_write_bytecode = True  # ROOT/code is read-only: never write __pycache__ there

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CODE = ROOT / "code"
RESULTS = HERE / "results"
if str(CODE) not in sys.path:
    sys.path.insert(0, str(CODE))

from common.travel_matrix import load_travel_matrix  # noqa: E402
from evaluation.adapter import _normalize_a1_form, _topological_service_order  # noqa: E402
from evaluation.run_conditions import PACKS  # noqa: E402
from evaluation.runner import load_benchmark_pack  # noqa: E402

LOGGED = {  # logged predictions of the repo's own runs (read only)
    "A4": {"dev": "dev-a4-v2-dev40-2026-12-01", "test": "test200-a4-v2-2026-12-01",
           "real": "real55-a4-v2-2026-12-01"},
    "A2": {"dev": "dev-dryrun-a2-dev40-run2-2026-11-29", "test": "test200-a1-a2-2026-11-29",
           "real": "real55-a1-a2-2026-11-30"},
}


def load_env() -> None:
    """Load the repo's .env without reading or printing it ourselves."""
    from dotenv import load_dotenv

    load_dotenv(CODE / ".env")


@lru_cache(maxsize=None)
def load_pack(name: str):
    """(case_inputs, references, expected_status by case id, split)."""
    path, split, _ = PACKS[name]
    matrix, _ = load_travel_matrix()
    inputs, refs, _ = load_benchmark_pack(path, travel_matrix=matrix)
    raw = json.loads(Path(path).read_text(encoding="utf-8"))["cases"]
    status = {str(c["case_id"]): c.get("expected_status") for c in raw}
    return inputs, refs, status, split


def completed_cases(name: str):
    """Cases whose gold status is 'completed' (a booking decision is expected)."""
    inputs, refs, status, _ = load_pack(name)
    return [(c, refs[c.case_id]) for c in inputs if status[c.case_id] == "completed"]


def clean_order(order: Any, services: Any) -> list[str] | None:
    """Order chain restricted to the requested services; None when fewer than two remain."""
    canon = {str(s).strip().lower(): str(s).strip() for s in services or ()}
    chain: list[str] = []
    for name in order or ():
        value = canon.get(str(name).strip().lower())
        if value is not None and value not in chain:
            chain.append(value)
    return chain if len(chain) >= 2 else None


def engine_intent(intent: Mapping[str, Any]) -> dict[str, Any]:
    """Reference (canonical_intent) or predicted intent -> the engine's intent shape.

    Time goes through the repo's own ``_normalize_a1_form``. budget_rm/distance_km map to
    budget/distance as in evaluation.scoring._intent_view. order_edges become a chain with the
    repo's ``_topological_service_order`` over the services named in an edge.
    """
    norm = _normalize_a1_form(intent)
    services = [str(s) for s in norm.get("services") or ()]
    order = norm.get("order")
    edges = [(int(a), int(b)) for a, b in norm.get("order_edges") or ()]
    if edges:
        involved = {i for e in edges for i in e}
        order = [s for s in _topological_service_order(services, edges) if services.index(s) in involved]
    window = norm.get("time")
    if isinstance(window, Mapping):
        window = {k: v for k, v in window.items() if v is not None} or None
    out = {
        "services": services or None,
        "date": norm.get("date"),
        "time": window,
        "order": clean_order(order, services),
        "budget": norm.get("budget") if norm.get("budget") is not None else norm.get("budget_rm"),
        "distance": norm.get("distance") if norm.get("distance") is not None else norm.get("distance_km"),
    }
    if norm.get("shop"):
        out["shop"] = norm["shop"]
    return out


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not Path(path).exists():
        return []
    return [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]


def append_jsonl(path: Path, row: Mapping[str, Any]) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with Path(path).open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")
        fh.flush()
        os.fsync(fh.fileno())


def write_jsonl(path: Path, rows) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def write_json(path: Path, data: Any) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, indent=2), encoding="utf-8")
