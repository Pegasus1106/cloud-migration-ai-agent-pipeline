"""Provider layer and SQLite Q&A store (offline: no network calls, fake credentials)."""

import threading

import pytest

from p1 import config, llm
from p1.core.sqlstore import SQLPlanStore, check_read_only_sql

ALL_KEYS = ["ASU_RC_API_KEY", "OPENAI_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEY", "AWS_ACCESS_KEY_ID",
            "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN", "AWS_BEARER_TOKEN_BEDROCK", "AWS_PROFILE",
            "OPENAI_BASE_URL", "AWS_REGION", "AWS_DEFAULT_REGION"]


@pytest.fixture
def no_env(monkeypatch, tmp_path):
    for k in ALL_KEYS:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(llm.Path, "home", lambda: tmp_path)  # no ~/.aws files
    llm.set_session_credentials(None)
    yield
    llm.set_session_credentials(None)


def test_resolve_specs():
    assert llm.resolve("gemini:gemini-2.5-flash") == ("gemini", "gemini-2.5-flash")
    # Bedrock ids contain ':' -- only a known provider name counts as a prefix
    assert llm.resolve("bedrock:us.amazon.nova-pro-v1:0") == ("bedrock", "us.amazon.nova-pro-v1:0")
    assert llm.resolve("openai:") == ("openai", llm.default_model("openai"))
    prov, name = llm.resolve("some-model")
    assert prov == llm.default_provider() and name == "some-model"
    assert llm.resolve(None)[1] == llm.default_model(llm.default_provider())
    assert llm.spec("bedrock", "us.anthropic.claude-sonnet-4-6") == "bedrock:us.anthropic.claude-sonnet-4-6"
    assert llm.spec("gemini") == f"gemini:{config.DEFAULT_MODELS['gemini']}"
    with pytest.raises(ValueError):
        llm.spec("not-a-provider")


def test_missing_credentials_and_reason(no_env):
    for prov in llm.PROVIDERS:
        assert not llm.llm_available(f"{prov}:x"), prov
        assert llm.unavailable_reason(f"{prov}:x")
    with pytest.raises(llm.LLMUnavailable):
        llm.get_llm("openai:gpt-4.1-mini")


def test_env_and_alt_env(no_env, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "g-key")  # alternative name accepted
    assert llm.llm_available("gemini:gemini-2.5-flash")
    monkeypatch.setenv("AWS_BEARER_TOKEN_BEDROCK", "bedrock-key")
    assert llm.llm_available("bedrock:us.amazon.nova-lite-v1:0")


def test_session_credentials_are_isolated_per_thread(no_env):
    seen = {}
    with llm.session_credentials({"OPENAI_API_KEY": "sk-session"}):
        assert llm.llm_available("openai:gpt-4.1-mini")

        def other():  # a new thread (another browser session) must not see these keys
            seen["other"] = llm.llm_available("openai:gpt-4.1-mini")
        t = threading.Thread(target=other)
        t.start()
        t.join()
    assert seen["other"] is False
    assert not llm.llm_available("openai:gpt-4.1-mini")


def test_factory_builds_every_provider_offline(no_env):
    creds = {"ASU_RC_API_KEY": "a", "OPENAI_API_KEY": "sk-test", "GOOGLE_API_KEY": "g",
             "AWS_ACCESS_KEY_ID": "AKIATEST", "AWS_SECRET_ACCESS_KEY": "secret", "AWS_REGION": "us-west-2"}
    with llm.session_credentials(creds):
        asu = llm.get_llm("asu:qwen3-coder-30b-a3b-instruct")
        assert asu.openai_api_base == config.ASU_BASE_URL and asu.temperature == 0.0
        oa = llm.get_llm("openai:gpt-4.1-mini")
        assert oa.model_name == "gpt-4.1-mini" and oa.temperature == 0.0
        reasoning = llm.get_llm("openai:gpt-5-mini")
        assert reasoning.temperature is None and reasoning.reasoning_effort == "low"
        gm = llm.get_llm("gemini:gemini-2.5-flash")
        assert "gemini-2.5-flash" in gm.model
        br = llm.get_llm("bedrock:us.amazon.nova-pro-v1:0")
        assert br.model_id == "us.amazon.nova-pro-v1:0" and br.region_name == "us-west-2"
        assert br.max_tokens <= 4096


def test_content_text_handles_blocks():
    assert llm.content_text("hi") == "hi"
    assert llm.content_text([{"type": "text", "text": "a"}, {"type": "tool_use", "id": "x"}, "b"]) == "ab"
    assert llm.content_text(None) == ""


# ----------------------------------------------------------------------------- SQLite store
def _state():
    servers = [
        {"Server_ID": "S1", "Hostname": "web-01", "App_Name": "Shop", "OS_Version": "Ubuntu 22.04", "Transfer_GB": 100,
         "Risk_Level": "High", "Risk_Score": 7, "Risk_Factor_Codes": ["OS_EOL", "COMPLIANCE"], "Wave_ID": 1},
        {"Server_ID": "S2", "Hostname": "db-01", "App_Name": "Shop", "OS_Version": "Windows 2012", "Transfer_GB": 900,
         "Risk_Level": "Low", "Risk_Score": 1, "Risk_Factor_Codes": [], "Wave_ID": 0, "Inbound_Degree": 1},
    ]
    return {"servers": servers, "edges": [{"src": "S1", "dst": "S2", "port": 5432, "bandwidth": 10.0}]}


def test_sql_store_answers_and_truncates():
    with SQLPlanStore(_state()) as store:
        rows, trunc = store.run_read("SELECT c.hostname FROM dependencies d JOIN servers c ON c.id = d.src "
                                     "JOIN servers x ON x.id = d.dst WHERE x.hostname = 'db-01'")
        assert rows == [{"hostname": "web-01"}] and not trunc
        rows, _ = store.run_read("SELECT id FROM servers WHERE ',' || risk_factors || ',' LIKE '%,OS_EOL,%'")
        assert rows == [{"id": "S1"}]
        rows, trunc = store.run_read("SELECT id FROM servers ORDER BY id", limit=1)
        assert rows == [{"id": "S1"}] and trunc


@pytest.mark.parametrize("sql", [
    "DELETE FROM servers", "UPDATE servers SET wave_id = 0", "DROP TABLE servers",
    "SELECT 1; DELETE FROM servers", "PRAGMA query_only = OFF", "ATTACH DATABASE 'x.db' AS x", "",
])
def test_sql_guard_rejects_writes(sql):
    ok, _ = check_read_only_sql(sql)
    assert not ok
    with SQLPlanStore(_state()) as store, pytest.raises(PermissionError):
        store.run_read(sql)


def test_sql_authorizer_blocks_writes_even_past_the_guard():
    import sqlite3
    with SQLPlanStore(_state()) as store:
        with pytest.raises(sqlite3.DatabaseError):
            store.conn.execute("DELETE FROM servers")
        assert store.run_read("SELECT count(*) AS n FROM servers")[0][0]["n"] == 2


def test_qa_agent_tool_loop_on_sqlite(monkeypatch):
    """The Q&A agent's ReAct loop runs end to end on the SQLite store (scripted fake model, no network)."""
    from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
    from langchain_core.messages import AIMessage

    from p1.agents import qa_agent

    class ToolFake(GenericFakeChatModel):
        def bind_tools(self, tools, **kwargs):
            return self

    script = iter([
        AIMessage(content="", tool_calls=[{"name": "run_sql", "id": "c1", "args": {"query": "DELETE FROM servers"}}]),
        AIMessage(content="", tool_calls=[{"name": "run_sql", "id": "c2", "args": {
            "query": "SELECT c.hostname FROM dependencies d JOIN servers c ON c.id = d.src "
                     "JOIN servers x ON x.id = d.dst WHERE x.hostname = 'db-01'"}}]),
        AIMessage(content="web-01 depends on db-01."),
    ])
    monkeypatch.setattr(qa_agent, "get_llm", lambda model=None: ToolFake(messages=script))
    with SQLPlanStore(_state()) as store:
        r = qa_agent.ask("Which servers depend on db-01?", store)
    assert r["error"] is None, r["error"]
    assert r["answer"] == "web-01 depends on db-01."
    assert r["language"] == "sql" and r["rows"] == [{"hostname": "web-01"}]
    assert r["attempts"] == 2 and r["query_errors"] == 1  # the DELETE was rejected, then self-corrected
