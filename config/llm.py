"""
config/llm.py
─────────────
Decides which LLM provider, API key, chat model and embedding model a run uses.

Two sources, in priority order:
  1. An explicit LLMConfig for the current run (entered in the Streamlit sidebar).
  2. .env: LLM_PROVIDER (+ LLM_MODEL), or the first provider that has a real key.

Supported providers: openrouter, openai, gemini, anthropic.
Gemini and OpenRouter/OpenAI use the OpenAI-compatible API through ChatOpenAI.
Anthropic uses ChatAnthropic. Anthropic has no embeddings API, so RAG falls back
to a local embedding model for that provider.

Keys are never written to logs, history or disk by this module.
"""

from __future__ import annotations

import json
import os
import re
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Iterator, Optional

from config.errors import RunError
from config.logging_setup import get_logger, register_secret

log = get_logger("llm")


@dataclass(frozen=True)
class ProviderSpec:
    label: str
    key_envs: tuple[str, ...]
    base_url: Optional[str]          # None for providers with a native SDK (Anthropic)
    default_model: str
    default_embedding: Optional[str]  # None -> local embeddings


PROVIDERS: dict[str, ProviderSpec] = {
    "openrouter": ProviderSpec(
        label="OpenRouter",
        key_envs=("OPENROUTER_API_KEY",),
        base_url="https://openrouter.ai/api/v1",
        default_model="google/gemma-4-26b-a4b-it:free",
        default_embedding="openai/text-embedding-3-small",
    ),
    "openai": ProviderSpec(
        label="OpenAI",
        key_envs=("OPENAI_API_KEY",),
        base_url="https://api.openai.com/v1",
        default_model="gpt-4o-mini",
        default_embedding="text-embedding-3-small",
    ),
    "gemini": ProviderSpec(
        label="Google Gemini",
        key_envs=("GEMINI_API_KEY", "GOOGLE_API_KEY"),
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        default_model="gemini-2.5-flash",
        default_embedding="gemini-embedding-001",
    ),
    "anthropic": ProviderSpec(
        label="Anthropic",
        key_envs=("ANTHROPIC_API_KEY",),
        base_url=None,
        default_model="claude-sonnet-5-5",
        default_embedding=None,
    ),
}


class ConfigError(RunError, ValueError):
    """The .env configuration is not usable."""


class MissingKeyError(RuntimeError):
    """Raised when a run starts without an API key for the chosen provider."""


def _is_placeholder(value: str) -> bool:
    v = value.strip().lower()
    return (
        not v
        or v.startswith(("your_", "your-"))
        or v.endswith("_here")
        or v in {"changeme", "xxx", "replace_me"}
    )


def env_key_for(provider: str) -> str:
    """Real (non-placeholder) key for a provider from the environment, or ''."""
    for name in PROVIDERS[provider].key_envs:
        value = os.getenv(name, "").strip()
        if value and not _is_placeholder(value):
            return value
    return ""


@dataclass(frozen=True)
class LLMConfig:
    provider: str
    api_key: str = field(repr=False)
    model: str
    embedding_model: Optional[str]  # None -> local embeddings

    @property
    def is_ready(self) -> bool:
        return bool(self.api_key)


def make_config(provider: str, model: str, ui_key: str = "") -> LLMConfig:
    """Config for a run started from the UI. A UI key wins over the .env key."""
    if provider not in PROVIDERS:
        raise ValueError(f"Unknown provider: {provider}")
    spec = PROVIDERS[provider]
    register_secret(ui_key)  # keep a UI-typed key out of every log line
    return LLMConfig(
        provider=provider,
        api_key=ui_key.strip() or env_key_for(provider),
        model=model.strip() or spec.default_model,
        embedding_model=spec.default_embedding,
    )


def env_config() -> LLMConfig:
    """Config from .env. LLM_PROVIDER picks the provider; otherwise the first provider with a key wins."""
    explicit = os.getenv("LLM_PROVIDER", "").strip().lower()
    if explicit:
        if explicit not in PROVIDERS:
            raise ConfigError(
                f"LLM_PROVIDER is set to an unsupported value. "
                f"Use one of: {', '.join(PROVIDERS)}"
            )
        provider = explicit
    else:
        provider = next(
            (name for name in PROVIDERS if env_key_for(name)),
            "openrouter",  # no key anywhere; the run will report the missing key
        )

    spec = PROVIDERS[provider]
    model = os.getenv("LLM_MODEL", "").strip() or spec.default_model
    embedding = spec.default_embedding
    if embedding and os.getenv("EMBEDDING_MODEL", "").strip() and explicit:
        embedding = os.getenv("EMBEDDING_MODEL").strip()
    return LLMConfig(
        provider=provider,
        api_key=env_key_for(provider),
        model=model,
        embedding_model=embedding,
    )


# ── Per-run override ───────────────────────────────────────────────────────────

_current: ContextVar[Optional[LLMConfig]] = ContextVar("llm_config", default=None)


def current_config() -> LLMConfig:
    """The config for the run in progress, falling back to .env."""
    return _current.get() or env_config()


@contextmanager
def use_config(config: Optional[LLMConfig]) -> Iterator[None]:
    """Apply a config for the duration of a run. None keeps the .env config."""
    if config is None:
        yield
        return
    token = _current.set(config)
    try:
        yield
    finally:
        _current.reset(token)


# ── Model factories ────────────────────────────────────────────────────────────

def _require_key(config: LLMConfig) -> None:
    if not config.is_ready:
        label = PROVIDERS[config.provider].label
        envs = " or ".join(PROVIDERS[config.provider].key_envs)
        raise MissingKeyError(
            f"No API key for {label}. Enter one in the sidebar, or set {envs} in .env."
        )


def clean_text(text: str) -> str:
    """Replace lone surrogates: they cannot be encoded into the next request."""
    return text.encode("utf-8", "replace").decode("utf-8")


def _not_an_object(arguments) -> bool:
    try:
        value = json.loads(arguments, strict=False)
    except (TypeError, ValueError):
        return False  # LangChain already reports these as invalid tool calls
    return value is not None and not isinstance(value, dict)


def _chat_openai_class():
    """
    ChatOpenAI that survives tool arguments which are valid JSON but not an object
    ([1,2], "s", 5). LangChain raises on those; here they become invalid tool calls,
    which the tool loop answers like any other malformed call.
    """
    from langchain_openai import ChatOpenAI

    class SafeChatOpenAI(ChatOpenAI):
        def _create_chat_result(self, response, generation_info=None):
            if not isinstance(response, dict) and hasattr(response, "model_dump"):
                response = response.model_dump(warnings=False)
            if isinstance(response, dict):
                for choice in response.get("choices") or []:
                    for call in ((choice or {}).get("message") or {}).get("tool_calls") or []:
                        function = call.get("function") or {}
                        if _not_an_object(function.get("arguments")):
                            function["arguments"] = "not an object: " + function["arguments"]
            return super()._create_chat_result(response, generation_info)

    return SafeChatOpenAI


def _chat_anthropic_class():
    """The same guard for Anthropic: a tool input that is not an object becomes empty."""
    from langchain_anthropic import ChatAnthropic  # optional dependency

    class SafeChatAnthropic(ChatAnthropic):
        def _format_output(self, data, **kwargs):
            for block in getattr(data, "content", None) or []:
                if getattr(block, "type", "") == "tool_use" and not isinstance(block.input, dict):
                    block.input = {}
            return super()._format_output(data, **kwargs)

    return SafeChatAnthropic


def as_text(content) -> str:
    """Plain text of a model or tool message. Content-block lists keep only the text blocks."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            b if isinstance(b, str)
            else str(b.get("text") or "") if isinstance(b, dict) and b.get("type") in (None, "text")
            else ""
            for b in content
        )
    return str(content)


def _default_timeout() -> float:
    from config.settings import settings  # imported late: settings imports this module

    return settings.LLM_TIMEOUT


def build_chat_model(config: Optional[LLMConfig] = None, temperature: float = 0.0,
                     max_tokens: int = 4096, timeout: Optional[float] = None):
    """SDK retries are off: settings.invoke_llm_with_retry is the only retry layer."""
    timeout = timeout or _default_timeout()
    config = config or current_config()
    _require_key(config)
    spec = PROVIDERS[config.provider]
    log.debug("chat model provider=%s model=%s temperature=%.1f max_tokens=%d",
              config.provider, config.model, temperature, max_tokens)

    if config.provider == "anthropic":
        # No temperature: current Claude models reject it.
        return _chat_anthropic_class()(
            model=config.model,
            api_key=config.api_key,
            max_tokens=max_tokens,
            default_request_timeout=timeout,
            max_retries=0,
        )

    return _chat_openai_class()(
        model=config.model,
        openai_api_key=config.api_key,
        openai_api_base=spec.base_url,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=timeout,
        max_retries=0,
    )


class LocalEmbeddings:
    """Embeddings that run locally through ChromaDB's bundled ONNX model. No API key needed."""

    def __init__(self) -> None:
        from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

        self._fn = DefaultEmbeddingFunction()

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[float(x) for x in vec] for vec in self._fn(texts)]

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]


def build_embeddings(config: Optional[LLMConfig] = None):
    config = config or current_config()
    if config.embedding_model is None:
        return LocalEmbeddings()

    _require_key(config)
    from langchain_openai import OpenAIEmbeddings

    return OpenAIEmbeddings(
        model=config.embedding_model,
        openai_api_key=config.api_key,
        openai_api_base=PROVIDERS[config.provider].base_url,
        # Skip tiktoken: it downloads OpenAI tokenizer files, and non-OpenAI
        # endpoints (OpenRouter, Gemini) do not need the client-side token check.
        check_embedding_ctx_length=False,
        timeout=_default_timeout(),
        max_retries=0,
    )


def embedding_collection_name(config: Optional[LLMConfig] = None) -> str:
    """Chroma collection per embedding space, so vectors from different models never mix."""
    config = config or current_config()
    space = config.embedding_model or "local-minilm"
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", f"{config.provider}-{space}").strip("-").lower()
    return f"research-{slug}"[:63].rstrip("-")
