"""Shared setup: import with cwd = app copy, after sourcing harness/env.sh."""
import json, os, sys, time, urllib.request

APP = "/tmp/claude-1000/s/196745769850/scratchpad/agents/B/app"
HARNESS = "/tmp/claude-1000/s/196745769850/scratchpad/harness"
os.environ["FAKE_LLM_URL"] = "http://127.0.0.1:8741/v1"
os.environ.setdefault("ANTHROPIC_API_URL", "http://127.0.0.1:8741")
os.chdir(APP)
sys.path[:0] = [APP, HARNESS]
import patch_llm  # noqa


def _post(path, obj):
    urllib.request.urlopen(urllib.request.Request(
        "http://127.0.0.1:8741" + path, data=json.dumps(obj).encode(), method="POST"), timeout=10).read()


def reset(): _post("/_reset", None)
def script(s): reset(); _post("/_script", s)
def reqs(): return json.load(urllib.request.urlopen("http://127.0.0.1:8741/_log", timeout=30))
def chat_reqs(): return [r for r in reqs() if r["role"] != "embeddings"]
def roles(): 
    from collections import Counter
    return dict(Counter(r["role"] for r in reqs()))
