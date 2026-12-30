"""HTTP attempts and elapsed time for ONE invoke_llm_with_retry() call, per failure type."""
import threading, time, collections
from common import *
from config import settings
from config.llm import LLMConfig, build_chat_model

cases = ["status=400","status=401","status=402","status=403","status=404","status=408","status=409",
         "status=413","status=422","status=429","status=500","status=502","status=503","status=529",
         "drop",
         "raw=not json at all",
         'raw={"error":{"message":"upstream","code":429}}',
         'raw={"id":"x","object":"chat.completion","created":1,"model":"m","choices":[]}']
reset()
out = {}
def run(c, provider="openrouter"):
    cfg = LLMConfig(provider, "fake-test-key-000000000000", "beh:" + c, None)
    t = time.time()
    try:
        r = settings.invoke_llm_with_retry(build_chat_model(cfg), "hi")
        res = f"returned {type(r).__name__} content={r.content!r}"[:70]
    except Exception as e:
        res = f"{type(e).__name__}: {str(e)[:60]}"
    out[(provider, c)] = (time.time() - t, res)
ts = [threading.Thread(target=run, args=(c,)) for c in cases]
ts += [threading.Thread(target=run, args=(c, "anthropic")) for c in ["status=400","status=401","status=429","status=529"]]
[t.start() for t in ts]; [t.join() for t in ts]
n = collections.Counter(("anthropic" if r["path"].endswith("/messages") else "openrouter", r["model"][4:]) for r in reqs())
print(f"{'provider':10} {'case':45} {'HTTP':>4} {'secs':>6}  outcome")
for k in out:
    print(f"{k[0]:10} {k[1][:45]:45} {n[k]:4d} {out[k][0]:6.1f}  {out[k][1]}")
