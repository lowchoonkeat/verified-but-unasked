import dataclasses
import json
from types import SimpleNamespace

import pytest

import llm_client
import llm_formaliser
import llm_formaliser_ask as ask
import run
import sfcommon
from evaluation.LLM_only_config import A3I0_SYSTEM_PROMPT
from evaluation.adapter import A3I0_REQUEST_STATUSES
from evaluation.runner import GeminiQuotaExhausted

B_HASH = "8cf8a32d067b8aa1d8cff3a480d269d7611f54e38b931b3016eddd6a2c69dbce"


def reply(status="complete", **extra):
    return {"services": ["Hair"], "date": "2025-07-17", "time_start": None, "time_end": None, "order": None,
            "budget": None, "distance": None, "request_status": status,
            "status_reason": None if status == "complete" else "why", **extra}


class Fake:
    def __init__(self, data=None):
        self.data, self.seen = data if data is not None else reply(), []

    def __call__(self, system, prompt, schema, *, tag):
        self.seen.append((system, prompt, schema, tag))
        return {"data": self.data, "usage": {}, "cached": False}


def all_cases():
    return [c for pack in ("dev", "test", "real") for c in sfcommon.load_pack(pack)[0]]


def test_prompt_contains_nothing_from_candidate_slots():
    for case in all_cases():
        fake = Fake()
        ask.AskAdapter(fake).run_case(case)
        system, prompt, schema, _ = fake.seen[0]
        # removing everything case-specific except the text and the clock leaves the input unchanged
        bare = dataclasses.replace(case, candidate_slots=(), shop_catalogue={}, vendor_opening_hours={},
                                   travel_matrix={})
        assert ask.user_prompt(bare) == prompt and system == ask.SYSTEM and schema == ask.SCHEMA
        assert set(json.loads(prompt)) == {"request_text", "scenario_clock_iso", "scenario_weekday"}
        sent = system + prompt + json.dumps(schema)
        for slot in case.candidate_slots:
            assert slot["slot_id"] not in sent and slot["vendor_id"] not in sent
            assert slot["package_id"] not in sent


def test_input_is_identical_to_b():
    for case in all_cases()[:40]:
        b, a = Fake(), Fake()
        llm_formaliser.FormaliserAdapter(b).run_case(case)
        ask.AskAdapter(a).run_case(case)
        assert a.seen[0][1] == b.seen[0][1]


def test_rules_are_verbatim_and_only_the_index_fragment_is_dropped():
    rules = ask.status_rules()
    assert ask.SYSTEM == llm_formaliser.SYSTEM + "\n\n" + rules
    assert rules.startswith(ask.BLOCK_START) and ask.BLOCK_LAST_LINE in rules
    cut = rules.index("still fill in every intent field you can") + len("still fill in every intent field you can")
    assert rules[:cut] + ask.DROPPED + rules[cut:] in A3I0_SYSTEM_PROMPT  # the only edit
    assert "feasible_ranked_indices" not in ask.SYSTEM and "clashing_plans" not in ask.SYSTEM


def test_schema_is_b_plus_two_fields():
    extra = {"request_status", "status_reason"}
    assert set(ask.SCHEMA["properties"]) - set(llm_formaliser.SCHEMA["properties"]) == extra
    assert set(ask.SCHEMA["required"]) - set(llm_formaliser.SCHEMA["required"]) == extra
    assert all(ask.SCHEMA["properties"][k] == v for k, v in llm_formaliser.SCHEMA["properties"].items())


@pytest.mark.parametrize("status,expected", [("needs_clarification", "clarification"),
                                             ("needs_review", "needs_review")])
def test_status_mapping_matches_the_repo(status, expected):
    assert A3I0_REQUEST_STATUSES[status] == expected
    pred = ask.AskAdapter(Fake(reply(status))).run_case(all_cases()[0])
    assert (pred.status, pred.condition, pred.selected_plan_id) == (expected, "B-ask", None)
    assert pred.status_reason == f"model_{status}: why"


def test_complete_goes_to_plan_case_and_missing_date_still_clarifies():
    case = all_cases()[0]
    done = ask.AskAdapter(Fake()).run_case(case)
    assert done.condition == "B-ask" and done.config_id == ask.CONFIG_ID and done.status == "completed"
    assert ask.AskAdapter(Fake(reply(date=None))).run_case(case).status == "clarification"
    assert ask.AskAdapter(Fake(reply(status="nope"))).run_case(case).status == "schema_invalid"


def test_b_config_hash_unchanged():
    assert llm_formaliser.FormaliserAdapter(None).config_hash() == B_HASH
    assert ask.AskAdapter(None).config_hash() != B_HASH


def test_resume_after_quota(tmp_path, monkeypatch):
    calls, limit = [], [7]

    class Client:
        def __init__(self, path):
            pass

        def __call__(self, system, prompt, schema, *, tag):
            if len(calls) >= limit[0]:
                raise GeminiQuotaExhausted("quota")
            calls.append(tag["case_id"])
            return {"data": reply("needs_review"), "usage": {}, "cached": False}

    monkeypatch.setattr(llm_client, "GeminiJSON", Client)
    monkeypatch.setattr(run, "RESULTS", tmp_path)
    out = tmp_path / "formaliser_ask_dev"
    with pytest.raises(SystemExit) as stop:
        run.cmd_formaliser_ask(SimpleNamespace(pack="dev"))
    assert stop.value.code == 2
    assert len(sfcommon.read_jsonl(out / "predictions.jsonl")) == 7 and not (out / "summary.json").exists()
    limit[0] = 1000
    run.cmd_formaliser_ask(SimpleNamespace(pack="dev"))
    assert len(calls) == len(set(calls)) == 40
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["conditions"]["B-ask"]["ambiguous"]["safe_abstentions"] == 6
    assert summary["conditions"]["B-ask"]["clear"]["false_abstentions"] == 34
    assert [p["pair"][1] for p in summary["paired_safe_abstention_ambiguous"]] == ["A4", "B"]
