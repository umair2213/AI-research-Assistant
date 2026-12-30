"""(a) LLM endpoint accepts and never answers; (b) persistent 429 with Retry-After: 60. One call each."""
import threading, time
from common import *
from config import settings
from config.llm import LLMConfig, build_chat_model

res = {}
def run(name, model):
    cfg = LLMConfig("openrouter", "fake-test-key-000000000000", model, None)
    t = time.time()
    try:
        settings.invoke_llm_with_retry(build_chat_model(cfg), "hi"); res[name] = ("returned", time.time() - t)
    except Exception as e:
        res[name] = (type(e).__name__, time.time() - t)
    print(f"{name} finished: {res[name][0]} after {res[name][1]:.1f}s", flush=True)
start = time.time()
a = threading.Thread(target=run, args=("hang", "beh:hang"), daemon=True)
b = threading.Thread(target=run, args=("429-retry-after-60", "beh:status=429;retry_after=60"), daemon=True)
a.start(); b.start()
b.join(800); a.join(max(0, 720 - (time.time() - start)))
log = json.load(urllib.request.urlopen("http://127.0.0.1:8741/_log", timeout=30)) if False else None
print(f"after {time.time()-start:.0f}s: hang thread still blocked={a.is_alive()}")
