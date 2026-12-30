"""Shared setup: fake env, patched provider URLs, helpers. Run with cwd = private app copy."""
import json, os, sys, urllib.request

S = "/tmp/claude-1000/s/196745769850/scratchpad"
APP = os.environ.get("APP_DIR", S + "/agents/E/app")
FAKE = "http://127.0.0.1:8721"
os.environ.setdefault("FAKE_LLM_URL", FAKE + "/v1")
sys.path[:0] = [APP, S + "/harness"]


def mode(**kw):
    urllib.request.urlopen(urllib.request.Request(FAKE + "/_mode", json.dumps(kw).encode()), timeout=10).read()


def reset():
    urllib.request.urlopen(urllib.request.Request(FAKE + "/_reset", b"null"), timeout=10).read()


def reqlog():
    return json.loads(urllib.request.urlopen(FAKE + "/_log", timeout=30).read())
