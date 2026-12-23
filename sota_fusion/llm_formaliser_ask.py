"""B-ask: condition B plus the repo's request-status rules, so it can decide to stop from text alone.

Same single call, model, settings and input as B (llm_formaliser). Only the system prompt and the
schema differ: B's SYSTEM text plus the request_status rules taken programmatically from
evaluation.LLM_only_config.A3I0_SYSTEM_PROMPT, and two extra output fields. Nothing about
candidate slots, shops or plans is sent. Condition B itself is not touched.

Dropped from the copied block (it refers to A3I-0's plan-index outputs, which B-ask has not):
    ", and return empty `feasible_ranked_indices` and `clashing_plans`"
"""

from __future__ import annotations

import copy
import json
from datetime import datetime

import llm_formaliser
import sfcommon  # noqa: F401  (puts the repo on sys.path)
from evaluation.LLM_only_config import A3I0_SYSTEM_PROMPT
from evaluation.adapter import A3I0_REQUEST_STATUSES, _sha256_json
from evaluation.runner import CaseInput, ConditionAdapter
from evaluation.scoring import ConditionPrediction

CONDITION = "B-ask"
CONFIG_ID = "b-ask-v1"
BLOCK_START = "Set `request_status` to exactly one value"
BLOCK_LAST_LINE = "Do not guess a value to avoid a non-complete status."
DROPPED = ", and return empty `feasible_ranked_indices` and `clashing_plans`"


def status_rules() -> str:
    """The repo's request_status block, from its first words to the end of the 'Do not guess' line."""
    start = A3I0_SYSTEM_PROMPT.index(BLOCK_START)
    end = A3I0_SYSTEM_PROMPT.index("\n", A3I0_SYSTEM_PROMPT.index(BLOCK_LAST_LINE, start))
    block = A3I0_SYSTEM_PROMPT[start:end]
    if block.count(DROPPED) != 1:
        raise ValueError("the request_status block changed: the fragment to drop is not there exactly once")
    return block.replace(DROPPED, "")


SYSTEM = llm_formaliser.SYSTEM + "\n\n" + status_rules()

SCHEMA = copy.deepcopy(llm_formaliser.SCHEMA)
SCHEMA["required"] += ["request_status", "status_reason"]
SCHEMA["properties"]["request_status"] = {"type": "string", "enum": list(A3I0_REQUEST_STATUSES)}
SCHEMA["properties"]["status_reason"] = {"type": "string", "nullable": True}


def user_prompt(case: CaseInput) -> str:
    """Identical to FormaliserAdapter.run_case's input (asserted in the tests)."""
    clock = datetime.fromisoformat(case.scenario_clock_iso)
    return json.dumps({"request_text": case.request_text, "scenario_clock_iso": case.scenario_clock_iso,
                       "scenario_weekday": clock.strftime("%A")}, ensure_ascii=False)


def _as_ask(pred: ConditionPrediction) -> ConditionPrediction:
    return ConditionPrediction.from_dict({**pred.to_dict(), "condition": CONDITION, "config_id": CONFIG_ID})


class AskAdapter(ConditionAdapter):
    condition = CONDITION
    config_id = CONFIG_ID

    def __init__(self, client) -> None:
        self.client = client
        self.checks: list[dict] = []

    def config_hash(self) -> str:
        from llm_client import CONFIG

        return _sha256_json({"config_id": CONFIG_ID, "model": CONFIG.config_hash(), "system": SYSTEM,
                             "schema": SCHEMA})

    def run_case(self, case_input: CaseInput, *, a1_form_fields=None) -> ConditionPrediction:
        reply = self.client(SYSTEM, user_prompt(case_input), SCHEMA,
                            tag={"condition": CONDITION, "case_id": case_input.case_id})
        common = dict(case_id=case_input.case_id, condition=CONDITION, config_id=CONFIG_ID)
        data = reply["data"]
        if data is None:
            return ConditionPrediction(status="schema_invalid", status_reason="unreadable_json", **common)
        status = data.get("request_status")
        if status not in A3I0_REQUEST_STATUSES:
            return ConditionPrediction(status="schema_invalid", status_reason=f"bad_request_status:{status!r}",
                                       **common)
        intent = llm_formaliser.to_intent(data)
        if status != "complete":
            reason = str(data.get("status_reason") or "").strip() or "no_reason_given"
            return ConditionPrediction(status=A3I0_REQUEST_STATUSES[status],
                                       status_reason=f"model_{status}: {reason}", extracted_intent=intent, **common)
        pred, check = llm_formaliser.plan_case(case_input, intent, condition=CONDITION)
        if check:
            self.checks.append({"case_id": case_input.case_id, **check})
        return _as_ask(pred)
