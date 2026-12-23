import json

import pytest

import analyse_ablation
import llm_formaliser
import llm_formaliser_ask as ask
import run_ablation
import run_local
import sfcommon
from test_local import ANSWER, serve  # noqa: F401  (fake llama-server fixture)


def test_conditions_combine_the_two_prompts_and_schemas():
    c = run_ablation.CONDITIONS
    assert c["FIELDS"][1:] == (llm_formaliser.SYSTEM, ask.SCHEMA)
    assert c["RULE"][1:] == (ask.SYSTEM, llm_formaliser.SCHEMA)
    assert c["NEUTRAL"][2] == llm_formaliser.SCHEMA and c["NO-ORDER"][2] == ask.SCHEMA


def test_neutral_text_is_the_ranking_section_at_the_length_of_the_stop_rule():
    text, rule = run_ablation.neutral_text(), ask.status_rules()
    assert abs(len(text) - len(rule)) <= 0.10 * len(rule)
    source = run_ablation.A3I0_SYSTEM_PROMPT.split(run_ablation.NEUTRAL_START)[1].split(run_ablation.NEUTRAL_END)[0]
    allowed = set(source.split("\n")) | {run_ablation.NEUTRAL_START, ""}
    assert set(text.split("\n")) <= allowed
    assert "request_status" not in text
    assert run_ablation.CONDITIONS["NEUTRAL"][1] == llm_formaliser.SYSTEM + "\n\n" + text


def test_no_order_removes_only_the_clause():
    system = run_ablation.CONDITIONS["NO-ORDER"][1]
    assert run_ablation.ORDER_CLAUSE not in system
    assert len(system) == len(ask.SYSTEM) - len(run_ablation.ORDER_CLAUSE)
    at = ask.SYSTEM.index(run_ablation.ORDER_CLAUSE)
    assert system[:at] + run_ablation.ORDER_CLAUSE + system[at:] == ask.SYSTEM


@pytest.mark.parametrize("name", list(run_ablation.CONDITIONS))
def test_run_sends_the_condition_text_writes_only_to_ablation_and_resumes(name, serve, tmp_path, monkeypatch):
    monkeypatch.setattr(run_ablation, "ABLATION_RESULTS", tmp_path)
    server = serve((200, json.dumps({**ANSWER, "request_status": "needs_review"})))
    state = {"file": "m.gguf", "quantization": "Q4", "sha256": "abc", "port": server.port}
    saved = run_local.LOCAL_RESULTS, run_local.CONDITIONS, run_local.write_json
    kw = dict(condition=name, model="qwen3-8b", pack="dev-v4", temperature=0.0, seed=0, workers=2, server=state)
    summary = run_ablation.run_one(**kw)
    assert (run_local.LOCAL_RESULTS, run_local.CONDITIONS, run_local.write_json) == saved
    system, schema = run_ablation.CONDITIONS[name][1:]
    assert server.bodies[0]["messages"][0]["content"] == system
    sent = server.bodies[0]["response_format"]["json_schema"]["schema"]
    assert list(sent["properties"]) == list(schema["properties"])
    out = tmp_path / "qwen3-8b" / name / "dev-v4" / "t0_s0"
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["system"] == system and manifest["condition"] == name and manifest["plan"] == "ABLATION_PLAN.md"
    preds = sfcommon.read_jsonl(out / "predictions.jsonl")
    assert len(preds) == summary["n"] == len(server.bodies)
    assert all(p["condition"] == name and p["extracted_intent"] for p in preds)
    assert run_ablation.run_one(**kw)["new_calls_this_invocation"] == 0

    # stored intents equal the journalled answers, and stopped requests are scored too
    run = analyse_ablation.read_run(tmp_path, "qwen3-8b", name, "dev-v4", 0.0, 0)
    assert analyse_ablation.intent_mismatches(run) == []
    m = analyse_ablation.measures(run, sfcommon.load_pack("dev-v4")[1], from_calls=False)
    stops = name in ("FIELDS", "NO-ORDER")
    assert (m["counts"]["false_stops"] == m["counts"]["n_clear"]) is stops
    assert m == analyse_ablation.measures(run, sfcommon.load_pack("dev-v4")[1], from_calls=True)


def test_mcnemar_counts_and_exact_p():
    r = analyse_ablation.mcnemar([True] * 5 + [False], [False] * 5 + [True])
    assert (r["b"], r["c"]) == (5, 1) and r["p"] == pytest.approx(14 / 64)
    assert analyse_ablation.mcnemar([True], [True])["p"] == 1.0


def test_analysis_reports_missing_ablation_runs(monkeypatch, tmp_path):
    monkeypatch.setattr(analyse_ablation, "CONDITIONS",
                        {k: (tmp_path, v[1]) for k, v in analyse_ablation.CONDITIONS.items()})
    a = analyse_ablation.analyse()
    assert len(a["primary_tests"]) == 12 and all(r["status"] == "missing" for r in a["primary_tests"])
    assert "missing" in analyse_ablation.markdown(a)


def test_sign_flip_is_exact_and_respects_clusters():
    import robustness

    assert robustness.sign_flip_p([1] * 6) == pytest.approx(2 / 64)
    assert robustness.sign_flip_p([2, 2, 2]) == pytest.approx(2 / 8)  # six cases from three people
    assert robustness.sign_flip_p([0, 0]) == 1.0
    assert robustness.respondent("real_50_R25_S") == "R25"


def test_irrelevant_text_is_length_matched_and_off_topic():
    target = len(run_ablation.ask.status_rules())
    text = run_ablation.IRRELEVANT_TEXT
    assert abs(len(text) - target) <= 0.10 * target
    words = set(text.lower().replace(".", " ").replace(",", " ").split())
    assert not words & {"request", "order", "sequence", "date", "service", "services", "time", "budget", "status", "first", "then"}
    assert run_ablation.CONDITIONS["IRRELEVANT"][1].startswith(llm_formaliser.SYSTEM)
    assert run_ablation.CONDITIONS["IRRELEVANT"][2] == llm_formaliser.SCHEMA
