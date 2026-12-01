"""LLM provider layer: one factory for every agent, four interchangeable back ends.

Providers (pick with P1_LLM_PROVIDER in .env, `--provider` on the CLI, or the web UI sidebar):

  asu      ASU Voyager, OpenAI-compatible (default; reproduces the Milestone 2 results)
  openai   OpenAI API, or any OpenAI-compatible endpoint via OPENAI_BASE_URL (Azure OpenAI,
           OpenRouter, Groq, a local vLLM/Ollama server, ...)
  gemini   Google Gemini API (Google AI Studio key)
  bedrock  Amazon Bedrock Converse API (access keys, a named profile, or a Bedrock API key)

A model is addressed by a *spec* ``"provider:model"``, e.g. ``"gemini:gemini-2.5-flash"`` or
``"bedrock:us.anthropic.claude-sonnet-4-6"``. A bare model name uses the default provider. The agents
keep passing one ``model`` string, so no agent code knows which provider it is talking to.

Credentials are resolved per field in this order:
  1. values set for the current session with ``set_session_credentials`` / ``session_credentials``
     (the web UI uses this, so keys pasted in the browser stay in that session's memory and never
     touch ``os.environ``, disk, logs, or ``run_log.json``);
  2. environment variables (and the local ``.env`` file loaded by ``p1.config``).
"""

from __future__ import annotations

import os
import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path

from p1 import config


class LLMUnavailable(RuntimeError):
    """Raised when the selected provider has no usable credentials; callers fall back to rules."""


@dataclass(frozen=True)
class CredField:
    env: str                      # environment variable that holds the value
    label: str                    # label shown in the UI
    secret: bool = True           # masked in the UI
    required: bool = True
    alt_env: tuple[str, ...] = ()  # also accepted, e.g. GEMINI_API_KEY for GOOGLE_API_KEY
    help: str = ""


@dataclass(frozen=True)
class Provider:
    key: str
    label: str
    models: tuple[str, ...]       # suggestions for the UI; any model id the provider accepts works
    fields: tuple[CredField, ...]
    package: str                  # pip package that implements the LangChain chat model
    docs: str = ""

    @property
    def default_model(self) -> str:
        return config.DEFAULT_MODELS[self.key]


PROVIDERS: dict[str, Provider] = {
    "asu": Provider(
        "asu", "ASU Voyager (OpenAI-compatible)",
        ("qwen3-coder-30b-a3b-instruct", "qwen3-235b-a22b", "gpt-oss-120b"),
        (CredField("ASU_RC_API_KEY", "ASU Voyager API key",
                   help="voyager.rc.asu.edu -> LLM Access -> Create Key. Needs ASU Wi-Fi or the ASU VPN."),
         CredField("P1_LLM_BASE_URL", "Endpoint URL", secret=False, required=False,
                   help=f"Default {config.ASU_BASE_URL}")),
        "langchain-openai", "https://voyager.rc.asu.edu/"),
    "openai": Provider(
        "openai", "OpenAI",
        ("gpt-4.1-mini", "gpt-4.1", "gpt-5-mini", "gpt-4o-mini"),
        (CredField("OPENAI_API_KEY", "OpenAI API key", help="platform.openai.com -> API keys"),
         CredField("OPENAI_BASE_URL", "Base URL (optional)", secret=False, required=False,
                   help="Leave empty for api.openai.com. Set it for Azure OpenAI or any OpenAI-compatible server."),
         CredField("OPENAI_ORG_ID", "Organization ID (optional)", secret=False, required=False)),
        "langchain-openai", "https://platform.openai.com/api-keys"),
    "gemini": Provider(
        "gemini", "Google Gemini",
        ("gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.5-flash-lite", "gemini-3-flash-preview"),
        (CredField("GOOGLE_API_KEY", "Gemini API key", alt_env=("GEMINI_API_KEY",),
                   help="aistudio.google.com -> Get API key"),),
        "langchain-google-genai", "https://aistudio.google.com/apikey"),
    "bedrock": Provider(
        "bedrock", "Amazon Bedrock",
        ("us.amazon.nova-pro-v1:0", "us.amazon.nova-2-lite-v1:0",
         "us.anthropic.claude-haiku-4-5-20251001-v1:0", "us.anthropic.claude-sonnet-4-6"),
        (CredField("AWS_ACCESS_KEY_ID", "AWS access key ID", secret=False, required=False,
                   help="IAM user/role with bedrock:InvokeModel. Or use a profile / Bedrock API key instead."),
         CredField("AWS_SECRET_ACCESS_KEY", "AWS secret access key", required=False),
         CredField("AWS_SESSION_TOKEN", "AWS session token (temporary credentials only)", required=False),
         CredField("AWS_BEARER_TOKEN_BEDROCK", "Bedrock API key (alternative to access keys)", required=False),
         CredField("AWS_REGION", "AWS region", secret=False, required=False, alt_env=("AWS_DEFAULT_REGION",),
                   help="Default us-east-1. Use a region where your model (or its us./eu. profile) is enabled."),
         CredField("AWS_PROFILE", "AWS profile name (optional)", secret=False, required=False)),
        "langchain-aws", "https://console.aws.amazon.com/bedrock/"),
}

# Per-session credentials (Streamlit runs every browser session in its own thread, and
# LangChain/LangGraph copy the context into their worker threads, so sessions never see each other's keys).
_SESSION: ContextVar[dict[str, str] | None] = ContextVar("p1_llm_credentials", default=None)


def _clean(values: dict[str, str] | None) -> dict[str, str]:
    return {k: str(v).strip() for k, v in (values or {}).items() if v is not None and str(v).strip()}


def set_session_credentials(values: dict[str, str] | None) -> None:
    """Set credentials for the current thread/context (call at the top of each UI script run)."""
    _SESSION.set(_clean(values))


@contextmanager
def session_credentials(values: dict[str, str] | None):
    token = _SESSION.set(_clean(values))
    try:
        yield
    finally:
        _SESSION.reset(token)


def _value(name: str, alt: tuple[str, ...] = ()) -> str | None:
    session = _SESSION.get() or {}
    for n in (name, *alt):
        v = (session.get(n) or os.environ.get(n) or "").strip()
        if v:
            return v
    return None


def _field_value(provider: str, env: str) -> str | None:
    for f in PROVIDERS[provider].fields:
        if f.env == env:
            return _value(f.env, f.alt_env)
    return _value(env)


# ----------------------------------------------------------------------------- model specs
def default_provider() -> str:
    return config.LLM_PROVIDER if config.LLM_PROVIDER in PROVIDERS else "asu"


def default_model(provider: str) -> str:
    if provider == default_provider() and config.AGENT_MODEL_OVERRIDE:
        return config.AGENT_MODEL_OVERRIDE
    return PROVIDERS[provider].default_model


def resolve(model: str | None = None) -> tuple[str, str]:
    """Split a model spec into (provider, model id). Bedrock ids contain ':' (``...-v1:0``),
    so only a known provider name before the first ':' counts as a prefix."""
    spec = (model or "").strip()
    if ":" in spec:
        head, tail = spec.split(":", 1)
        if head.strip().lower() in PROVIDERS:
            prov = head.strip().lower()
            return prov, tail.strip() or default_model(prov)
    prov = default_provider()
    return prov, spec or default_model(prov)


def spec(provider: str | None = None, model: str | None = None) -> str:
    """Build a canonical "provider:model" spec (used by the CLI and the UI)."""
    if provider:
        prov = provider.strip().lower()
        if prov not in PROVIDERS:
            raise ValueError(f"Unknown LLM provider '{provider}'. Choose one of: {', '.join(PROVIDERS)}")
        if model and ":" in model and model.split(":", 1)[0].lower() in PROVIDERS:
            return describe(model)
        return f"{prov}:{(model or '').strip() or default_model(prov)}"
    return describe(model)


def describe(model: str | None = None) -> str:
    prov, name = resolve(model)
    return f"{prov}:{name}"


# ----------------------------------------------------------------------------- credentials
def _aws_shared_files_exist() -> bool:
    home = Path.home() / ".aws"
    return (home / "credentials").exists() or (home / "config").exists()


_ROLE_CACHE: dict[str, tuple[float, bool]] = {}


def _aws_role_credentials() -> bool:
    """True when the AWS default chain finds credentials that are not keys/profiles: an EC2 instance
    role, an ECS task role, or web identity. Only probed when P1_AWS_USE_ROLE=1 or a container/role
    hint is present, so laptops never wait on the instance-metadata timeout. Cached for 5 minutes."""
    hinted = os.environ.get("P1_AWS_USE_ROLE") == "1" or any(
        os.environ.get(k) for k in ("AWS_CONTAINER_CREDENTIALS_RELATIVE_URI", "AWS_CONTAINER_CREDENTIALS_FULL_URI",
                                    "AWS_WEB_IDENTITY_TOKEN_FILE"))
    if not hinted:
        return False
    now = time.time()
    hit = _ROLE_CACHE.get("chain")
    if hit and now - hit[0] < 300:
        return hit[1]
    try:
        import boto3
        ok = boto3.Session().get_credentials() is not None
    except Exception:  # noqa: BLE001 - treated as "no credentials"
        ok = False
    _ROLE_CACHE["chain"] = (now, ok)
    return ok


def missing_credentials(provider: str) -> list[str]:
    """Names of the settings still needed for `provider` (empty list = ready)."""
    if provider == "bedrock":
        has_keys = _field_value("bedrock", "AWS_ACCESS_KEY_ID") and _field_value("bedrock", "AWS_SECRET_ACCESS_KEY")
        if has_keys or _field_value("bedrock", "AWS_BEARER_TOKEN_BEDROCK") or _field_value("bedrock", "AWS_PROFILE") \
                or _aws_shared_files_exist() or _aws_role_credentials():
            return []
        return ["AWS_ACCESS_KEY_ID + AWS_SECRET_ACCESS_KEY (or AWS_BEARER_TOKEN_BEDROCK, or AWS_PROFILE)"]
    return [f.env for f in PROVIDERS[provider].fields if f.required and not _value(f.env, f.alt_env)]


def llm_available(model: str | None = None) -> bool:
    return not missing_credentials(resolve(model)[0])


def unavailable_reason(model: str | None = None) -> str:
    prov, _ = resolve(model)
    missing = missing_credentials(prov)
    if not missing:
        return ""
    return (f"{PROVIDERS[prov].label}: missing {', '.join(missing)}. Add it to .env (see .env.example), enter it in "
            "the web UI sidebar, or run in rule-only mode (--no-llm).")


def api_key() -> str | None:
    """Back-compat helper: the ASU Voyager key, if configured."""
    return _value("ASU_RC_API_KEY")


# ----------------------------------------------------------------------------- factory
def _is_openai_reasoning(name: str) -> bool:
    n = name.lower().split("/")[-1]
    return n.startswith(("o1", "o3", "o4", "gpt-5")) and "chat" not in n


def get_llm(model: str | None = None, temperature: float = 0.0):
    """Return a LangChain chat model for `model` (a spec or bare id). Raises LLMUnavailable without credentials."""
    prov, name = resolve(model)
    missing = missing_credentials(prov)
    if missing:
        raise LLMUnavailable(unavailable_reason(model))
    try:
        if prov in ("asu", "openai"):
            return _openai_compatible(prov, name, temperature)
        if prov == "gemini":
            return _gemini(name, temperature)
        if prov == "bedrock":
            return _bedrock(name, temperature)
    except ImportError as exc:
        raise LLMUnavailable(f"{PROVIDERS[prov].label} needs `pip install {PROVIDERS[prov].package}` ({exc}).") from exc
    raise LLMUnavailable(f"Unknown LLM provider '{prov}'")


def _openai_compatible(prov: str, name: str, temperature: float):
    from langchain_openai import ChatOpenAI

    kwargs: dict = {"model": name, "timeout": config.LLM_TIMEOUT_SEC, "max_tokens": config.LLM_MAX_TOKENS,
                    "max_retries": config.LLM_MAX_RETRIES}
    if prov == "asu":
        kwargs.update(api_key=_value("ASU_RC_API_KEY"), base_url=_value("P1_LLM_BASE_URL") or config.ASU_BASE_URL,
                      temperature=temperature)
        return ChatOpenAI(**kwargs)
    kwargs["api_key"] = _value("OPENAI_API_KEY")
    if base := _value("OPENAI_BASE_URL"):
        kwargs["base_url"] = base
    if org := _value("OPENAI_ORG_ID"):
        kwargs["organization"] = org
    if _is_openai_reasoning(name):
        # o-series / GPT-5 reasoning models reject temperature != 1; keep them fast and deterministic-ish.
        kwargs["reasoning_effort"] = os.environ.get("P1_REASONING_EFFORT", "low")
    else:
        kwargs["temperature"] = temperature
    return ChatOpenAI(**kwargs)


def _gemini(name: str, temperature: float):
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(model=name, google_api_key=_value("GOOGLE_API_KEY", ("GEMINI_API_KEY",)),
                                  temperature=temperature, max_output_tokens=config.LLM_MAX_TOKENS,
                                  timeout=config.LLM_TIMEOUT_SEC, max_retries=config.LLM_MAX_RETRIES)


def _bedrock(name: str, temperature: float):
    from botocore.config import Config
    from langchain_aws import ChatBedrockConverse

    region = _field_value("bedrock", "AWS_REGION") or "us-east-1"
    # Older Nova/Llama models cap output well below Claude; 4k is plenty for every agent here.
    max_tokens = config.LLM_MAX_TOKENS if "anthropic" in name else min(config.LLM_MAX_TOKENS, 4096)
    kwargs: dict = {
        "model": name, "region_name": region, "temperature": temperature, "max_tokens": max_tokens,
        "config": Config(connect_timeout=10, read_timeout=int(config.LLM_TIMEOUT_SEC),
                         retries={"max_attempts": config.LLM_MAX_RETRIES + 1, "mode": "adaptive"}),
    }
    key_id, secret = _field_value("bedrock", "AWS_ACCESS_KEY_ID"), _field_value("bedrock", "AWS_SECRET_ACCESS_KEY")
    if key_id and secret:
        kwargs.update(aws_access_key_id=key_id, aws_secret_access_key=secret)
        if token := _field_value("bedrock", "AWS_SESSION_TOKEN"):
            kwargs["aws_session_token"] = token
    elif bearer := _field_value("bedrock", "AWS_BEARER_TOKEN_BEDROCK"):
        kwargs["bedrock_api_key"] = bearer
    elif profile := _field_value("bedrock", "AWS_PROFILE"):
        kwargs["credentials_profile_name"] = profile
    return ChatBedrockConverse(**kwargs)


# ----------------------------------------------------------------------------- health check
def check_connection(model: str | None = None) -> dict:
    """Exercise the three capabilities the agents rely on: plain chat, tool calling, structured output.
    Returns {"model": spec, "ok": bool, "steps": [{"step", "ok", "latency_ms", "detail"}]}."""
    from langchain_core.messages import HumanMessage
    from langchain_core.tools import tool
    from pydantic import BaseModel, Field

    @tool
    def get_wave_limit(dataset: str) -> str:
        """Return the per-wave transfer limit in GB for a dataset."""
        return "3000"

    class Verdict(BaseModel):
        answer: int = Field(description="The numeric answer")
        unit: str = Field(description="Unit of the answer")

    steps: list[dict] = []

    def run(step: str, fn):
        t = time.time()
        try:
            detail = fn()
            steps.append({"step": step, "ok": True, "latency_ms": int((time.time() - t) * 1000), "detail": detail})
        except Exception as exc:  # noqa: BLE001 - reported to the user
            steps.append({"step": step, "ok": False, "latency_ms": int((time.time() - t) * 1000),
                          "detail": f"{type(exc).__name__}: {str(exc)[:300]}"})

    try:
        llm = get_llm(model)
    except LLMUnavailable as exc:
        return {"model": describe(model), "ok": False, "steps": [{"step": "credentials", "ok": False,
                                                                  "latency_ms": 0, "detail": str(exc)}]}
    run("chat", lambda: content_text(llm.invoke([HumanMessage(content="Reply with exactly: OK")]).content)[:80])

    def _tools():
        msg = llm.bind_tools([get_wave_limit]).invoke(
            [HumanMessage(content="What is the wave limit for dataset D1? Use the tool.")])
        calls = [c["name"] for c in (msg.tool_calls or [])]
        if "get_wave_limit" not in calls:
            raise RuntimeError(f"model did not call the tool (got: {calls or content_text(msg.content)[:120]})")
        return f"called {calls}"
    run("tool calling", _tools)

    def _structured():
        out = llm.with_structured_output(Verdict).invoke(
            [HumanMessage(content="Three waves of 1,000 GB each: total volume? Answer as number + unit.")])
        if not isinstance(out, Verdict):
            raise RuntimeError(f"unexpected output type {type(out).__name__}")
        return out.model_dump()
    run("structured output", _structured)
    return {"model": describe(model), "ok": all(s["ok"] for s in steps), "steps": steps}


def content_text(content) -> str:
    """Text of a message `content` that may be a string or a list of content blocks (Gemini, Bedrock)."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") in (None, "text") and isinstance(block.get("text"), str):
                parts.append(block["text"])
        return "".join(parts)
    return "" if content is None else str(content)
