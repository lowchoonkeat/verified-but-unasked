"""B alone: one Gemini call formalises the request, a fixed Z3 encoder solves it.

Adaptation of Hao et al. 2025: the paper has the LLM write solution steps and then Z3 code. Here
the LLM only fills a fixed intent JSON and smt_core is the encoder. No grammar parser and no
source-quote gate. Plans are labelled and ranked by the engine's own schedule_plans, so the
repo's scorer can be used unchanged; Z3 satisfiability is cross-checked against it.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime

import sfcommon
import smt_core
from engine.pipeline import _extract_vendor_kl_distances
from engine.scheduler import schedule_plans
from engine.snapshot import bind_candidates
from evaluation.runner import CaseInput, ConditionAdapter
from evaluation.scoring import ConditionPrediction

SERVICES = ["Hair", "Nail", "Facial", "Badminton", "Gym", "Swimming"]
CONFIG_ID = "b-formaliser-v1"
_CLOCK = re.compile(r"^(?:(?:[01]\d|2[0-3]):[0-5]\d|24:00)$")

SCHEMA = {
    "type": "object",
    "required": ["services", "date", "time_start", "time_end", "order", "budget", "distance"],
    "properties": {
        "services": {"type": "array", "nullable": True, "items": {"type": "string", "enum": SERVICES}},
        "date": {"type": "string", "nullable": True},
        "time_start": {"type": "string", "nullable": True},
        "time_end": {"type": "string", "nullable": True},
        "order": {"type": "array", "nullable": True, "items": {"type": "string", "enum": SERVICES}},
        "budget": {"type": "number", "nullable": True},
        "distance": {"type": "number", "nullable": True},
    },
}

SYSTEM = (
    "Translate a customer's booking request into constraints for a solver. Use only what the "
    "request states; put null for anything not stated. services: the requested services, mapped to "
    "Hair, Nail, Facial, Badminton, Gym, Swimming. date: the one requested day as YYYY-MM-DD, "
    "resolved against the scenario clock. time_start and time_end: the earliest start and latest "
    "end of the whole visit, 24-hour HH:MM; give only the side that is stated, and null for vague "
    "wording without a clock time or a definite part of the day. order: the services in visit "
    "sequence, only if the request states a sequence (a plain list joined by 'and' is not an "
    "order). budget: the total limit in RM. distance: the limit in km from central Kuala Lumpur."
)


def to_intent(data) -> dict:
    """Model JSON -> engine intent; malformed values become null."""
    data = data or {}
    canon = {s.lower(): s for s in SERVICES}
    services = list(dict.fromkeys(canon[str(s).lower()] for s in data.get("services") or () if str(s).lower() in canon))
    day = str(data.get("date") or "").strip()
    try:
        date.fromisoformat(day)
    except ValueError:
        day = ""
    window = {k: str(data[f"time_{k}"]) for k in ("start", "end")
              if data.get(f"time_{k}") is not None and _CLOCK.match(str(data[f"time_{k}"]))}

    def number(key):
        value = data.get(key)
        return value if isinstance(value, (int, float)) and value >= 0 else None

    return {"services": services or None, "date": day or None, "time": window or None,
            "order": sfcommon.clean_order(data.get("order"), services), "budget": number("budget"),
            "distance": number("distance")}


def plan_case(case: CaseInput, intent: dict, *, condition: str = "B") -> tuple[ConditionPrediction, dict]:
    common = dict(case_id=case.case_id, condition=condition, config_id=CONFIG_ID, extracted_intent=intent)
    missing = [k for k in ("services", "date") if not intent.get(k)]
    if missing:
        return ConditionPrediction(status="clarification", status_reason=f"missing:{','.join(missing)}", **common), {}
    bound = bind_candidates(intent, case.candidate_slots, case.shop_catalogue)
    if bound is None:
        return ConditionPrediction(status="completed", status_reason="intent_candidate_mismatch",
                                   intent_candidate_mismatch=True, **common), {}
    sched = schedule_plans(bound, intent, case.travel_matrix,
                           vendor_kl_distances=_extract_vendor_kl_distances(case.shop_catalogue))
    pool = smt_core.build_pool({**intent, "services": list(bound)}, case.candidate_slots, case.shop_catalogue)
    sat = smt_core.SmtCase(intent, pool, case.travel_matrix).check()[0]
    pred = ConditionPrediction(status="completed", selected_plan_id=sched.selected_plan_id,
                               predicted_plan_violations=sched.plan_violations,
                               presented_plan_ids=sched.presented_plan_ids, **common)
    return pred, {"z3_sat": sat, "agrees_with_engine": sat == (sched.selected_plan_id is not None)}


class FormaliserAdapter(ConditionAdapter):
    condition = "B"
    config_id = CONFIG_ID

    def __init__(self, client) -> None:
        self.client = client
        self.checks: list[dict] = []

    def config_hash(self) -> str:
        from evaluation.adapter import _sha256_json
        from llm_client import CONFIG

        return _sha256_json({"config_id": CONFIG_ID, "model": CONFIG.config_hash(), "system": SYSTEM,
                             "schema": SCHEMA})

    def run_case(self, case_input: CaseInput, *, a1_form_fields=None) -> ConditionPrediction:
        clock = datetime.fromisoformat(case_input.scenario_clock_iso)
        prompt = json.dumps({"request_text": case_input.request_text,
                             "scenario_clock_iso": case_input.scenario_clock_iso,
                             "scenario_weekday": clock.strftime("%A")}, ensure_ascii=False)
        reply = self.client(SYSTEM, prompt, SCHEMA, tag={"condition": "B", "case_id": case_input.case_id})
        if reply["data"] is None:
            return ConditionPrediction(case_id=case_input.case_id, condition="B", config_id=CONFIG_ID,
                                       status="schema_invalid", status_reason="unreadable_json")
        pred, check = plan_case(case_input, to_intent(reply["data"]))
        if check:
            self.checks.append({"case_id": case_input.case_id, **check})
        return pred
