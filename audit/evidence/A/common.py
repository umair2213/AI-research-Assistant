import os, sys, json, urllib.request
BASE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(BASE, "app")
H = "/tmp/claude-1000/s/196745769850/scratchpad/harness"
sys.path[:0] = [APP, H]
os.chdir(APP)
os.environ.setdefault("FAKE_LLM_URL", "http://127.0.0.1:8731/v1")
import patch_llm  # noqa
def post(path, obj=None):
    urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8731"+path, data=json.dumps(obj).encode(), method="POST")).read()
def llm_log(): return json.load(urllib.request.urlopen("http://127.0.0.1:8731/_log"))
def hits(): return json.load(urllib.request.urlopen("http://127.0.0.1:8632/_hits"))
