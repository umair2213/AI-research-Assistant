"""Effective timeouts, and HTTP attempts per failing LLM call."""
import time, sys, collections
from common import *
import patch_llm  # noqa
from config.llm import make_config, build_chat_model, build_embeddings
import agents.research_graph as rg

cfg = make_config("openrouter", "m", "sk-user-key-000000000000")
m = build_chat_model(cfg)
print("chat request_timeout:", m.request_timeout, "| sdk client.timeout:", m.root_client.timeout,
      "| sdk max_retries:", m.root_client.max_retries, "| httpx timeout:", m.root_client._client.timeout)
e = build_embeddings(cfg)
print("embed request_timeout:", e.request_timeout, "| sdk client.timeout:", e.client._client.timeout,
      "| max_retries:", e.client._client.max_retries)
a = make_config("anthropic", "claude-sonnet-5-5", "sk-ant-fake-000000000000")
am = build_chat_model(a)
print("anthropic default_request_timeout:", am.default_request_timeout, "| max_retries:", am.max_retries)
for status in (401, 404, 429, 500):
    reset(); mode(chat_status=status)
    t = time.perf_counter()
    try:
        rg.run_research("x", llm_config=cfg); r = "ok"
    except Exception as exc:
        r = type(exc).__name__
    n = sum(1 for x in reqlog() if x["kind"] == "chat")
    print(f"HTTP {status}: {n} HTTP attempts for ONE LLM call, gave up after {time.perf_counter()-t:.1f}s -> {r}")
