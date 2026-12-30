"""Shared setup for specialist C repro scripts. Run with cwd = a private app copy.

Start the fake first:  $VENV/bin/python fake_c.py 8751
Each script does `import common` before importing app modules.
Every script uses a throwaway data directory (common.DATA) for chroma/output.
"""
import json
import os
import shutil
import sys
import tempfile
import urllib.request

C = os.path.dirname(os.path.abspath(__file__))
S = os.path.dirname(os.path.dirname(C))
APP = os.path.join(C, "app")
sys.path[:0] = [APP, os.path.join(S, "harness")]

FAKE = "http://127.0.0.1:8751"
os.environ["FAKE_LLM_URL"] = FAKE + "/v1"
os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"
# plain-http third parties (arXiv, Wikipedia) go to the fake unless a script unsets this
if not os.environ.get("REAL_NET"):
    os.environ["http_proxy"] = FAKE
    os.environ["https_proxy"] = "http://127.0.0.1:9"  # nothing listens: no accidental https egress

DATA = tempfile.mkdtemp(prefix="data-", dir=C)
os.environ["CHROMA_PERSIST_DIR"] = os.environ.get("C_CHROMA") or os.path.join(DATA, "chroma_db")

_direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def ctl(**kw):
    _direct.open(urllib.request.Request(FAKE + "/_ctl", json.dumps(kw).encode(),
                                        {"Content-Type": "application/json"}), timeout=5).read()


def reset():
    _direct.open(urllib.request.Request(FAKE + "/_reset", b"{}", {"Content-Type": "application/json"}),
                 timeout=5).read()


def log():
    return json.loads(_direct.open(FAKE + "/_log", timeout=5).read())


def load_app():
    import patch_llm  # noqa: F401
