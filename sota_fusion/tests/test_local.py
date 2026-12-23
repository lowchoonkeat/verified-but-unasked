import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import analyse_local
import llm_formaliser
import llm_formaliser_ask as ask
import local_client
import local_server
import run_local
import sfcommon

ANSWER = {"services": ["Hair"], "date": "2025-07-17", "time_start": None, "time_end": None, "order": None,
          "budget": None, "distance": None, "request_status": "complete", "status_reason": None}


class Server:
    """A fake llama-server. ``script`` holds (status, content) replies; the last one repeats."""

    def __init__(self, *script):
        self.script, self.bodies = list(script) or [(200, json.dumps(ANSWER))], []
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                owner.bodies.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                status, content = owner.script.pop(0) if len(owner.script) > 1 else owner.script[0]
                body = json.dumps({"choices": [{"message": {"content": content}, "finish_reason": "stop"}],
                                   "usage": {"prompt_tokens": 11, "completion_tokens": 7}}).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.http.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()


@pytest.fixture
def serve():
    servers = []

    def make(*script):
        servers.append(Server(*script))
        return servers[-1]

    yield make
    for s in servers:
        s.http.shutdown()
        s.http.server_close()


def client(tmp_path, url, **kw):
    kw.setdefault("model", "qwen3-8b")
    return local_client.LocalJSON(tmp_path / "calls.jsonl", gguf_sha256="abc", base_url=url, backoff=0, **kw)


def call(c, prompt="p"):
    return c(ask.SYSTEM, prompt, ask.SCHEMA, tag={"case_id": "x"})


# ---------------------------------------------------------------- schema

def test_schema_nullable_becomes_union_with_null_and_order_is_kept():
    before = json.dumps(ask.SCHEMA)
    out = local_client.convert_schema(ask.SCHEMA)
    assert json.dumps(ask.SCHEMA) == before  # the original is untouched
    assert list(out["properties"]) == list(ask.SCHEMA["properties"])
    assert out["required"] == ask.SCHEMA["required"]
    assert "nullable" not in json.dumps(out)
    services = out["properties"]["services"]["anyOf"]
    assert services == [{"type": "array", "items": {"type": "string", "enum": llm_formaliser.SERVICES}},
                        {"type": "null"}]
    assert out["properties"]["date"] == {"anyOf": [{"type": "string"}, {"type": "null"}]}
    assert out["properties"]["request_status"] == ask.SCHEMA["properties"]["request_status"]


def test_request_body(tmp_path, serve):
    server = serve()
    call(client(tmp_path, server.url, temperature=0.7, seed=3))
    body = server.bodies[0]
    assert body["messages"] == [{"role": "system", "content": ask.SYSTEM}, {"role": "user", "content": "p"}]
    assert body["response_format"]["type"] == "json_schema"
    sent = body["response_format"]["json_schema"]["schema"]
    assert list(sent["properties"]) == list(ask.SCHEMA["properties"])
    assert (body["temperature"], body["seed"], body["max_tokens"]) == (0.7, 3, 2048)
    assert (body["top_p"], body["top_k"], body["min_p"], body["repeat_penalty"]) == (1.0, 0, 0.0, 1.0)
    assert body["chat_template_kwargs"] == {"enable_thinking": False}
    call(client(tmp_path, server.url, model="mistral-nemo-12b"))
    assert "chat_template_kwargs" not in server.bodies[-1]


# ---------------------------------------------------------------- cache

def test_cache_replays_and_every_setting_is_in_the_key(tmp_path, serve):
    server = serve()
    first = call(client(tmp_path, server.url))
    again = call(client(tmp_path, server.url))  # a new object reads the journal
    assert (first["cached"], again["cached"], again["data"]) == (False, True, ANSWER)
    assert len(server.bodies) == 1
    base = client(tmp_path, server.url)
    key = base.key(ask.SYSTEM, "p", ask.SCHEMA)
    for other in (dict(temperature=0.7), dict(seed=1), dict(model="mistral-nemo-12b")):
        assert client(tmp_path, server.url, **other).key(ask.SYSTEM, "p", ask.SCHEMA) != key
    assert local_client.LocalJSON(tmp_path / "c", model="qwen3-8b", gguf_sha256="other").key(
        ask.SYSTEM, "p", ask.SCHEMA) != key
    assert base.key(ask.SYSTEM + " ", "p", ask.SCHEMA) != key
    assert base.key(ask.SYSTEM, "q", ask.SCHEMA) != key
    reordered = {**ask.SCHEMA, "properties": dict(reversed(list(ask.SCHEMA["properties"].items())))}
    assert base.key(ask.SYSTEM, "p", reordered) != key


def test_cut_off_journal_line_is_ignored_and_not_merged_with_the_next(tmp_path, serve):
    server = serve()
    (tmp_path / "calls.jsonl").write_text('{"key": "half', encoding="utf-8")
    call(client(tmp_path, server.url))
    assert call(client(tmp_path, server.url))["cached"] is True


# ---------------------------------------------------------------- retries and failures

def test_server_errors_are_retried(tmp_path, serve):
    server = serve((503, ""), (500, ""), (200, json.dumps(ANSWER)))
    assert call(client(tmp_path, server.url))["data"] == ANSWER
    assert len(server.bodies) == 3


def test_persistent_server_error_and_client_error_raise_and_are_not_cached(tmp_path, serve):
    server = serve((500, ""))
    with pytest.raises(local_client.ProviderError):
        call(client(tmp_path, server.url))
    assert len(server.bodies) == local_client.MAX_ATTEMPTS
    bad = serve((400, ""))
    c = client(tmp_path, bad.url)
    with pytest.raises(local_client.ProviderError):
        call(c, "other")
    assert len(bad.bodies) == 1 and not c.cache


def test_unreachable_server_is_retried(tmp_path):
    c = client(tmp_path, "http://127.0.0.1:1", timeout=2)
    with pytest.raises(local_client.ProviderError):
        call(c)
    assert c.calls_made == local_client.MAX_ATTEMPTS


@pytest.mark.parametrize("content", ["not json", '{"services": ["Hair"]', "[1]", "{}", None])
def test_invalid_output_is_kept_as_none_and_never_retried(tmp_path, serve, content):
    server = serve((200, content))
    assert call(client(tmp_path, server.url))["data"] is None
    assert call(client(tmp_path, server.url))["data"] is None
    assert len(server.bodies) == 1


@pytest.mark.parametrize("condition", ["B", "B-ask"])
def test_invalid_output_scores_as_technical_failure(tmp_path, serve, condition):
    inputs, refs, _, split = sfcommon.load_pack("dev-v4")
    server = serve((200, "nope"))
    adapter = run_local.CONDITIONS[condition][0](client(tmp_path, server.url))
    for case in (next(c for c in inputs if refs[c.case_id].is_ambiguous),
                 next(c for c in inputs if not refs[c.case_id].is_ambiguous)):
        record = run_local.score_case(refs[case.case_id], adapter.run_case(case), split=split)
        assert record["outcome"] == "technical_failure"
        tally = run_local.tally([record])
        assert (tally["correct"], tally["false_stops"], tally["correct_stops"]) == (0, 0, 0)


# ---------------------------------------------------------------- prompts

def test_adapters_send_exactly_the_original_modules_prompts():
    class Fake:
        def __call__(self, system, prompt, schema, *, tag):
            self.seen = (system, prompt, schema)
            return {"data": dict(ANSWER), "usage": {}, "cached": False}

    assert run_local.CONDITIONS["B"][1] == llm_formaliser.SYSTEM
    assert run_local.CONDITIONS["B-ask"][1] == ask.SYSTEM
    assert ask.SYSTEM == llm_formaliser.SYSTEM + "\n\n" + ask.status_rules()
    for pack in run_local.PACKS:
        for case in sfcommon.load_pack(pack)[0][:10]:
            for adapter_cls, system, schema in run_local.CONDITIONS.values():
                fake = Fake()
                adapter_cls(fake).run_case(case)
                assert fake.seen == (system, ask.user_prompt(case), schema)


# ---------------------------------------------------------------- whole run

def test_run_one_writes_a_complete_resumable_run(tmp_path, serve, monkeypatch):
    server = serve()
    monkeypatch.setattr(run_local, "LOCAL_RESULTS", tmp_path)
    state = {"file": "f.gguf", "quantization": "Q4_K_M", "sha256": "abc", "port": server.port, "slots": 4}
    kw = dict(model="qwen3-8b", condition="B-ask", pack="dev-v4", temperature=0.0, seed=0, workers=4, server=state)
    summary = run_local.run_one(**kw)
    assert summary["n"] == summary["valid_json"] == 40
    assert summary["new_calls_this_invocation"] == len(server.bodies)
    again = run_local.run_one(**kw)
    assert again["new_calls_this_invocation"] == 0 and len(server.bodies) == summary["new_calls_this_invocation"]
    folder = tmp_path / "qwen3-8b" / "B-ask" / "dev-v4" / "t0_s0"
    assert len(sfcommon.read_jsonl(folder / "predictions.jsonl")) == 40
    assert json.loads((folder / "manifest.json").read_text(encoding="utf-8"))["gguf_sha256"] == "abc"
    with pytest.raises(SystemExit):
        run_local.run_one(**{**kw, "server": {**state, "sha256": "changed"}})


def test_slots_shrink_until_the_model_fits():
    gib = 2 ** 30
    assert local_server.slots_that_fit(5 * gib, 147456, 11000, 4) == 4
    assert local_server.slots_that_fit(int(7.2 * gib), 204800, 9400, 4) == 1
    assert local_server.slots_that_fit(12 * gib, 204800, 11000, 4) == 0


# ---------------------------------------------------------------- analysis

def test_holm():
    assert analyse_local.holm([0.01, 0.04, 0.03], m=3) == pytest.approx([0.03, 0.06, 0.06])
    assert analyse_local.holm([0.001, None, 0.5])[0] == pytest.approx(0.012)  # m stays 12
    assert analyse_local.holm([0.5, None, 0.001]) == [1.0, None, pytest.approx(0.012)]


def test_verdict_rules():
    def h(direction=True, p=0.01, status="ok"):
        return {"status": status, "direction_as_stated": direction, "p_holm": p}

    assert analyse_local.verdict(h(), h()) == "replicated"
    assert analyse_local.verdict(h(), h(p=0.05)) == "same direction"
    assert analyse_local.verdict(h(), h(direction=False)) == "not replicated"
    assert analyse_local.verdict(h(), {"status": "missing"}) == "missing"


def write_run(root, condition, run, correct_stops, false_stops, correct, model="qwen3-8b", pack="real-v2"):
    clear, unclear = analyse_local.SIZES[pack]
    rows = []
    for i in range(clear + unclear):
        ambiguous = i >= clear
        j = i - clear
        rows.append({"case_id": f"c{i}", "strata": {"is_ambiguous": ambiguous},
                     "end_to_end": {"strict_correct": not ambiguous and i < correct},
                     "selective_risk": {"safe_abstention": (j < correct_stops) if ambiguous else None,
                                        "false_abstention": None if ambiguous else i >= clear - false_stops}})
    folder = root / model / condition / pack / run
    sfcommon.write_jsonl(folder / "case_scores.jsonl", rows)
    sfcommon.write_json(folder / "summary.json", {})


def test_analysis_counts_directions_and_missing_runs(tmp_path):
    write_run(tmp_path, "B", "t0_s0", correct_stops=3, false_stops=0, correct=27)
    write_run(tmp_path, "B-ask", "t0_s0", correct_stops=20, false_stops=9, correct=19)
    for seed, stops in ((1, 18), (2, 20)):
        write_run(tmp_path, "B-ask", f"t0.7_s{seed}", correct_stops=stops, false_stops=9, correct=19)
    out = analyse_local.analyse(tmp_path)
    assert len(out["primary_tests"]) == 12
    tests = {t["hypothesis"]: t for t in out["primary_tests"]
             if t["model"] == "qwen3-8b" and t["set"] == "real-v2"}
    assert (tests["H1"]["only_f_plus_s"], tests["H1"]["only_f"]) == (17, 0)
    assert tests["H1"]["p"] == pytest.approx(2 * 0.5 ** 17)
    assert tests["H1"]["p_holm"] == pytest.approx(12 * 2 * 0.5 ** 17)
    assert all(tests[k]["direction_as_stated"] for k in tests)
    verdicts = {(v["model"], v["set"]): v["verdict"] for v in out["verdicts"]}
    assert verdicts[("qwen3-8b", "real-v2")] == "replicated"
    assert verdicts[("mistral-nemo-12b", "test-v4")] == "missing"
    row = next(r for r in out["secondary"]
               if (r["model"], r["set"], r["condition"]) == ("qwen3-8b", "real-v2", "B-ask"))
    assert row["runs"] == 2 and row["missing_seeds"] == [3, 4, 5]
    assert (row["correct_stops"]["mean"], row["correct_stops"]["min"], row["correct_stops"]["max"]) == (19, 18, 20)
    assert "missing" in (tmp_path / "analysis.md").read_text(encoding="utf-8")
