import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import analyse_local_systems as als
import run_local_systems as rls
import sfcommon
from evaluation import adapter as repo

PROPOSALS = json.dumps({"proposals": []})
TOOL_ARGS = {"request_status": "needs_review", "status_reason": "vague", "intent": {},
             "feasible_ranked_indices": [], "clashing_plans": []}


GOOD = {"A4": {"content": PROPOSALS}, "A3I-0": {"content": json.dumps(TOOL_ARGS)}}


def text(body) -> str:
    return "".join(map(chr, body["prompt"]))


class Server:
    """Fake llama-server. ``reply(body)`` returns (status, message dict or error text)."""

    def __init__(self, reply):
        self.reply, self.bodies, self.templates, self.paths = reply, [], [], []
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                sent = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                owner.paths.append(self.path)
                if self.path == "/apply-template":
                    owner.templates.append(sent)
                    status, out = 200, {"prompt": "<s>" + sent["messages"][1]["content"]}
                elif self.path == "/completion":
                    owner.bodies.append(sent)
                    status, message = owner.reply(sent)
                    out = ({"error": message} if status != 200 else
                           {"content": message["content"], "stop_type": message.get("stop", "eos"),
                            "tokens_evaluated": len(sent["prompt"]), "tokens_predicted": 7})
                elif self.path == "/tokenize" and "parse_special" in sent:  # one id per character
                    status, out = 200, {"tokens": [ord(c) for c in sent["content"]]}
                elif self.path == "/tokenize":
                    status, out = 200, {"tokens": [0] * (len(sent["content"]) // 4)}
                else:
                    owner.bodies.append(sent)
                    status, message = owner.reply(sent)
                    out = ({"error": message} if status != 200 else
                           {"choices": [{"message": message, "finish_reason": "stop"}],
                            "usage": {"prompt_tokens": 11, "completion_tokens": 7}})
                body = json.dumps(out).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.http.server_address[1]
        threading.Thread(target=self.http.serve_forever, daemon=True).start()


@pytest.fixture
def serve(tmp_path, monkeypatch):
    monkeypatch.setattr(rls, "OUT", tmp_path)
    servers = []

    def make(reply):
        servers.append(Server(reply))
        return servers[-1]

    yield make
    for s in servers:
        s.http.shutdown()
        s.http.server_close()


def run(server, system, limit=3, model="qwen3-8b"):
    state = {"sha256": "abc", "port": server.port, "slots": 2, "ctx_per_slot": 16384}
    return rls.run_one(model=model, system=system, pack="dev-v4", server=state, limit=limit, backoff=0)


def ok(system):
    return lambda body: (200, GOOD[system])


def a4_limit():
    """Number of leading dev-v4 cases that gives at least two model calls."""
    from engine.pipeline import StatelessIARSEngine

    seen = []

    class Spy:
        def propose(self, **kw):
            seen.append(kw["case_id"])

    ids = [c.case_id for c in sfcommon.load_pack("dev-v4")[0]]
    for case in sfcommon.load_pack("dev-v4")[0]:
        StatelessIARSEngine().parse_and_plan_snapshot(case, fallback=Spy())
    return ids.index(seen[1]) + 1


def test_a4_request_body(serve):
    server = serve(ok("A4"))
    original = repo._make_genai_client
    summary = run(server, "A4", a4_limit())
    assert repo._make_genai_client is original  # patch undone
    body = server.bodies[0]
    assert body["messages"][0]["content"] == repo.A4_FALLBACK_SYSTEM_PROMPT
    assert body["response_format"]["json_schema"]["schema"] == repo.A4_FALLBACK_SCHEMA
    assert "tools" not in body and set(server.paths) == {"/v1/chat/completions"}
    assert (body["max_tokens"], body["temperature"], body["seed"]) == (2048, 0.0, 0)
    assert body["chat_template_kwargs"] == {"enable_thinking": False}
    assert summary["model_calls"] == len(server.bodies) == summary["cases_with_model_call"] >= 2


def test_a3i0_request_body_and_tool_arguments(serve, tmp_path):
    server = serve(ok("A3I-0"))
    summary = run(server, "A3I-0")
    body, template = server.bodies[0], server.templates[0]
    function = template["tools"][0]["function"]
    assert function["name"] == repo.A3I0_TOOL_NAME and body["json_schema"] == function["parameters"]
    assert template["chat_template_kwargs"] == {"enable_thinking": False}
    assert [m["role"] for m in template["messages"]] == ["system", "user"]
    assert text(body).endswith('<tool_call>\n{"name": "submit_booking_evaluation", "arguments": ')
    assert (body["temperature"], body["seed"], body["cache_prompt"]) == (0.0, 0, False)
    assert "/v1/chat/completions" not in server.paths
    assert list(function["parameters"]["properties"]) == list(rls.A3I0_RESPONSE_SCHEMA["properties"])
    assert "nullable" not in json.dumps(function["parameters"])
    assert "HH:MM" in function["parameters"]["properties"]["intent"]["properties"]["time"]["anyOf"][0][
        "properties"]["start"]["description"]
    assert body["n_predict"] == 4096 and "response_format" not in body
    assert summary["statuses"] == {"needs_review": 3}
    assert (tmp_path / "qwen3-8b" / "A3I-0" / "dev_trial" / "summary.json").exists()


def test_nemo_opening(serve):
    server = serve(ok("A3I-0"))
    run(server, "A3I-0", limit=1, model="mistral-nemo-12b")
    assert text(server.bodies[0]).endswith('[TOOL_CALLS][{"name": "submit_booking_evaluation", "arguments": ')
    assert "chat_template_kwargs" not in server.templates[0]


@pytest.mark.parametrize("message", [(200, {"content": "no call"}),
                                     (200, {"content": '{"request_status": ', "stop": "limit"}),
                                     (500, "Failed to parse input")])
def test_bad_output_retries_once_then_schema_invalid(serve, message):
    server = serve(lambda body: message)
    summary = run(server, "A3I-0", limit=1)
    assert len(server.bodies) == 2
    assert "failed strict schema validation" in text(server.bodies[1])
    assert summary["statuses"] == {"schema_invalid": 1} and summary["technical_failures"] == 1


@pytest.mark.parametrize("system", ["A4", "A3I-0"])
def test_transport_error_aborts_without_saving_the_case(serve, tmp_path, system):
    server = serve(lambda body: (503, "busy"))
    with pytest.raises(rls.LocalTransportError):
        run(server, system, a4_limit())
    folder = tmp_path / "qwen3-8b" / system / "dev_trial"
    saved = sfcommon.read_jsonl(folder / "predictions.jsonl")
    assert not (folder / "summary.json").exists()
    # only cases that needed no model call were saved: A4 did not fall back to the grammar
    assert all(r["calls"] == [] for r in sfcommon.read_jsonl(folder / "case_calls.jsonl"))
    assert len(saved) < a4_limit()
    if system == "A3I-0":
        assert saved == []


def test_resume_skips_saved_cases_and_uses_the_cache(serve, tmp_path):
    server = serve(ok("A3I-0"))
    run(server, "A3I-0")
    calls = len(server.bodies)
    run(server, "A3I-0")
    assert len(server.bodies) == calls
    folder = tmp_path / "qwen3-8b" / "A3I-0" / "dev_trial"
    (folder / "predictions.jsonl").unlink()
    summary = run(server, "A3I-0")
    assert len(server.bodies) == calls and summary["model_calls"] == 3  # replayed from calls.jsonl
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["relaxed_limits"] == {"deadline_seconds": 3600}
    assert manifest["adapter_config_hash_repo"] != manifest["adapter_config_hash_run"]
    state = {"sha256": "other", "port": server.port, "slots": 2, "ctx_per_slot": 16384}
    with pytest.raises(SystemExit):
        rls.run_one(model="qwen3-8b", system="A3I-0", pack="dev-v4", server=state, limit=3)


def test_limit_and_context_are_checked(serve):
    state = {"sha256": "abc", "port": 1, "slots": 1, "ctx_per_slot": 4096}
    with pytest.raises(SystemExit):
        rls.run_one(model="qwen3-8b", system="A4", pack="dev-v4", server=state)
    with pytest.raises(SystemExit):
        rls.run_one(model="qwen3-8b", system="A4", pack="test-v4", server=state, limit=2)


def test_typed_schema_and_encoding():
    branches = rls.typed_schema()["properties"]["proposals"]["items"]["anyOf"]
    assert [b["properties"]["field"]["enum"][0] for b in branches] == list(
        ["services", "date", "time", "order", "budget", "distance"])
    for b in branches:
        assert list(b["properties"]) == b["required"] == ["field", "value_json", "source_quote"]
    out = rls.encode_values('{"proposals": [{"field": "budget", "value_json": 80, "source_quote": "q"}, '
                            '{"field": "date", "value_json": "2025-07-18", "source_quote": "d"}]}')
    assert [p["value_json"] for p in json.loads(out)["proposals"]] == ["80", '"2025-07-18"']
    for cut in ('{"proposals": [{"field": "budget", "value_', "", '{"proposals": [{}]}'):
        assert rls.encode_values(cut) == cut


def test_typed_run_passes_encoded_values_to_the_repo(serve, tmp_path):
    cases = {c.case_id: c for c in sfcommon.load_pack("dev-v4")[0]}
    limit = a4_limit()

    def reply(body):
        request = json.loads(body["messages"][1]["content"].split("\n\n")[0])
        return 200, {"content": json.dumps({"proposals": [
            {"field": "budget", "value_json": 80, "source_quote": request["request_text"][:5]}]})}

    server = serve(reply)
    summary = run(server, "A4-typed", limit)
    folder = tmp_path / "qwen3-8b" / "A4-typed" / "dev_trial"
    attempts = sfcommon.read_jsonl(folder / "model_attempts.jsonl")
    assert {a["status"] for a in attempts} == {"ok"} and als.accepted_proposals(folder) == summary["model_calls"]
    row = sfcommon.read_jsonl(folder / "calls.jsonl")[0]
    assert json.loads(row["content"])["proposals"][0]["value_json"] == 80
    assert json.loads(row["converted"])["proposals"][0]["value_json"] == "80"
    sent = server.bodies[0]["response_format"]["json_schema"]["schema"]
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    assert sent == manifest["schema_sent"] == rls.typed_schema()
    assert manifest["plan_sha256"] != manifest["typed_plan_sha256"] and summary["workers"] == 1
    assert len(cases) == 40
    plain = rls.build_manifest("qwen3-8b", "A4", "dev-v4",
                               {"sha256": "abc", "ctx_per_slot": 16384}, limit)
    assert "schema_sent" not in plain and "connection" not in plain


def write_cell(folder, pack, correct, stops):
    refs = sfcommon.load_pack(pack)[1]
    rows, clear, unclear = [], 0, 0
    for cid, ref in refs.items():
        ambiguous = ref.is_ambiguous
        rows.append({"case_id": cid, "outcome": "x", "strata": {"is_ambiguous": ambiguous},
                     "end_to_end": {"strict_correct": not ambiguous and clear < correct},
                     "selective_risk": {"safe_abstention": unclear < stops if ambiguous else None,
                                        "false_abstention": None if ambiguous else False}})
        clear, unclear = clear + (not ambiguous), unclear + ambiguous
    sfcommon.write_jsonl(folder / "case_scores.jsonl", rows)
    sfcommon.write_jsonl(folder / "predictions.jsonl", [{"universe_status": "full"}])
    sfcommon.write_json(folder / "summary.json", {})


def test_hosted_llm_only_row(tmp_path):
    ids = list(sfcommon.load_pack("real-v2")[1])

    def write(folder, cases):
        sfcommon.write_jsonl(folder / "predictions.jsonl", [
            {"case_id": i, "condition": "A3I-0", "config_id": "c",
             "status": "unavailable" if i == ids[0] else "needs_review", "universe_status": "full"} for i in cases])

    results, rerun = tmp_path / "results", tmp_path / "rerun"
    write(rerun / "real-v2", ids[:-1])
    out = als.hosted_llm_only("real-v2", results, rerun)
    assert (out["status"], out["have"], out["need"]) == ("missing", len(ids) - 1, len(ids))
    write(results / "realv2-a3i0-2026-12-22", ids)
    out = als.hosted_llm_only("real-v2", results, rerun)
    assert out["technical_failures"] == 1 and out["source"].startswith(str(results))
    write(rerun / "real-v2", ids)
    assert als.hosted_llm_only("real-v2", results, rerun)["source"].startswith(str(rerun))


def test_analysis_missing_cells_and_eight_tests(tmp_path):
    local, systems = tmp_path / "local", tmp_path / "systems"
    cells = [(m, p) for m in als.MODELS for p in als.SETS]
    for model, pack in cells:
        write_cell(local / model / "B-ask" / pack / "t0_s0", pack, correct=10, stops=10)
    for model, pack in cells[:-1]:
        write_cell(systems / model / "A4" / pack, pack, correct=20, stops=10)
    hosted = tmp_path / "none"
    out = als.analyse(local, systems, hosted, hosted)
    assert "(have 0/200)" in als.markdown(out)
    assert len(out["primary_tests"]) == 8
    assert [t.get("status") for t in out["primary_tests"]].count("missing") == 2
    assert out["primary_tests"][0]["holm_p"] == "missing"
    assert "missing" in als.markdown(out)
    write_cell(systems / cells[-1][0] / "A4" / cells[-1][1], cells[-1][1], correct=20, stops=10)
    out = als.analyse(local, systems, hosted, hosted)
    typed = out["exploratory_typed"]
    assert all(t["status"] == "missing" for t in typed["tests_against_grammar"])
    for model, pack in cells:
        write_cell(systems / model / "A4-typed" / pack, pack, correct=20, stops=10)
    out = als.analyse(local, systems, hosted, hosted)
    typed = out["exploratory_typed"]
    assert len(typed["tests_against_grammar"]) == 12 and len(out["primary_tests"]) == 8
    assert all(0 <= t["p_uncorrected"] <= 1 for t in typed["tests_against_grammar"])
    assert "p (uncorrected)" in als.markdown(out)
    p1 = out["primary_tests"][0]
    assert (p1["only_hybrid"], p1["only_f_plus_s"]) == (10, 0)
    assert p1["holm_p"] == pytest.approx(8 * 2 * 0.5 ** 10)
    assert [r for r in out["descriptive"] if r["system"].startswith(("grammar", "hosted Hybrid"))
            and "status" in r] == []
