"""B-style interactive plan repair (Hao et al. 2025, sec. 3.4) on top of smt_core.

Loop: Z3 says unsat -> minimal core + collected facts -> the LLM proposes ONE modification of a
relaxable field -> validate -> simulated user accepts or refuses (pinned constraints) -> re-solve
in the same full-world universe. At most 10 iterations.

What the LLM is given (unless no_reason): the minimal unsat core, and facts read from the pool
that each ignore all of the customer's constraints, so none of them states the optimal repair:
  - per service: cheapest price, smallest distance from central KL, earliest start, latest end,
    shortest duration
  - cheapest total price = sum of the per-service cheapest prices (a lower bound)
  - shortest span (first start to last end) of any non-overlapping, travel-feasible plan
The history lists each earlier suggestion with its outcome. With no_reason=True the core and the
facts are withheld (the paper's 'No Reason' ablation); history and user feedback remain.
"""

from __future__ import annotations

import json
import re
from typing import Any, Mapping

import repair
import smt_core
from engine.scheduler import make_plan_id

MAX_ITERATIONS = 10
FIELDS = ("time_start", "time_end", "budget", "distance", "order")
_CLOCK = re.compile(r"^(?:(?:[01]\d|2[0-3]):[0-5]\d|24:00)$")

SCHEMA = {
    "type": "object",
    "required": ["field", "new_value", "explanation"],
    "properties": {
        "field": {"type": "string", "enum": list(FIELDS)},
        "new_value": {"type": "string"},
        "explanation": {"type": "string"},
    },
}

SYSTEM = (
    "A customer's same-day booking request has no feasible plan. A constraint solver checked every "
    "available slot. Suggest exactly ONE modification that relaxes one of the customer's stated "
    "constraints so that a plan can be found, changing as few constraints and as little as possible. "
    "Services, date, shop, the rule that services cannot overlap and travel time between shops can "
    "never be changed. Allowed fields: time_start (an earlier HH:MM), time_end (a later HH:MM), "
    "budget (a higher number in RM), distance (a larger number in km from central Kuala Lumpur), "
    "order (new_value 'drop': the services may happen in any order). Only change a constraint that "
    "current_intent actually states. Accepted changes stay in current_intent; if it is still "
    "infeasible you will be asked again. Never repeat a suggestion the customer refused, and never "
    "propose changing a constraint the customer said they will not change."
)


def collected_info(intent, pool, matrix) -> dict[str, Any]:
    day = str(intent.get("date"))[:10]
    per_service = {}
    for service, slots in sorted(pool.items()):
        if not slots:
            per_service[service] = "no slots on this date"
            continue
        times = [smt_core.slot_interval(a, day) for a in slots]
        per_service[service] = {
            "cheapest_price_rm": min(float(a["price"]) for a in slots),
            "nearest_distance_km": min(float(a["distance_from_kl_km"]) for a in slots),
            "earliest_start": repair._clock_text(min(t[0] for t in times)),
            "latest_end": repair._clock_text(max(t[1] for t in times)),
            "shortest_duration_minutes": int(min(t[1] - t[0] for t in times)),
        }
    info: dict[str, Any] = {"per_service": per_service}
    if all(pool.values()) and pool:
        info["cheapest_total_price_rm_lower_bound"] = round(
            sum(v["cheapest_price_rm"] for v in per_service.values()), 2)
        free = {k: intent.get(k) for k in ("services", "date")}
        spans = [hi - lo for _, lo, hi, *_ in repair._plans(free, pool, matrix)]
        info["shortest_feasible_span_minutes"] = int(min(spans)) if spans else None
    return info


def apply_modification(intent: Mapping[str, Any], field: str, value: str) -> tuple[dict | None, str | None]:
    """(new intent, None) or (None, why it is not a valid relaxation)."""
    if field not in smt_core.stated_constraints(intent):
        return None, f"{field} is not a stated constraint of the current intent"
    text = str(value).strip()
    out = dict(intent)
    if field == "order":
        if text.lower() != "drop":
            return None, "order can only be dropped (new_value 'drop')"
        out["order"] = None
        return out, None
    if field in ("budget", "distance"):
        try:
            number = float(text.lower().replace("rm", "").replace("km", "").replace(",", "").strip())
        except ValueError:
            return None, f"{field} must be a number"
        if not (float(intent[field]) < number < 1e6):
            return None, f"{field} must be higher than {intent[field]}"
        out[field] = number
        return out, None
    if not _CLOCK.match(text):
        return None, f"{field} must be HH:MM"
    ws, we = smt_core.window_bounds(intent)
    minutes = int(text[:2]) * 60 + int(text[3:])
    window = dict(intent["time"])
    if field == "time_start":
        if not minutes < ws:
            return None, "time_start must be earlier than the current start"
        window.pop("after", None)
        window["start"] = text
        out["time"] = window
        if smt_core.window_bounds(out) != (minutes, we):
            return None, "this start would change the meaning of the end time"
    else:
        absolute = minutes + 1440 if minutes <= 360 and (we > 1440 or minutes < (ws or 0)) else minutes
        if not absolute > we:
            return None, "time_end must be later than the current end"
        window.pop("before", None)
        window["end"] = text
        out["time"] = window
        if smt_core.window_bounds(out) != (ws, absolute):
            return None, "this end time cannot be expressed"
    return out, None


def run_loop(case_id: str, intent: Mapping[str, Any], clock_iso: str, client, *, pinned=(), no_reason=False,
             pool=None, matrix=None, max_iterations: int = MAX_ITERATIONS) -> dict[str, Any]:
    """``client(system, prompt, schema, tag=...)`` -> {'data', 'usage', 'cached'} (see llm_client)."""
    from server.world import load_world

    matrix = matrix if matrix is not None else load_world().travel_matrix
    pool = pool if pool is not None else repair.world_pool(intent, clock_iso)
    pinned = set(pinned)
    info = None if no_reason else collected_info(intent, pool, matrix)
    current = dict(intent)
    history: list[dict[str, Any]] = []
    tokens = {"prompt_tokens": 0, "output_tokens": 0, "thinking_tokens": 0}
    llm_calls = 0
    solver = smt_core.SmtCase(current, pool, matrix)
    success = solver.check()[0]

    while not success and len(history) < max_iterations:
        payload: dict[str, Any] = {"current_intent": current, "scenario_clock": clock_iso}
        if not no_reason:
            payload["unsat_core"] = solver.minimal_core()
            payload["collected_info"] = info
        payload["history"] = history
        reply = client(SYSTEM, json.dumps(payload), SCHEMA,
                       tag={"condition": "B-repair-noreason" if no_reason else "B-repair", "case_id": case_id,
                            "iteration": len(history) + 1})
        llm_calls += 1
        for key in tokens:
            tokens[key] += reply["usage"].get(key) or 0
        data = reply["data"] or {}
        field, value = str(data.get("field")), str(data.get("new_value"))
        entry = {"suggestion": {"field": field, "new_value": value}}
        history.append(entry)
        updated, problem = apply_modification(current, field, value)
        if problem:
            entry["outcome"] = f"invalid: {problem}"
        elif field in pinned:
            entry["outcome"] = f"refused by customer: I will not change my {field}."
        else:
            current = updated
            solver = smt_core.SmtCase(current, pool, matrix)
            success = solver.check()[0]
            entry["outcome"] = "accepted, a plan exists" if success else "accepted, but still no feasible plan"

    result: dict[str, Any] = {"success": success, "iterations": len(history), "llm_calls": llm_calls,
                              "tokens": tokens, "history": history, "final_intent": current,
                              **repair.intent_changes(intent, current)}
    if success:
        best = repair.best_feasible(current, pool, matrix)
        plan = best[1]
        result.update(proposed_plan_id=make_plan_id(plan), requires_confirmation=True,
                      certified=repair.certify(current, plan, pool, matrix))
    return result
