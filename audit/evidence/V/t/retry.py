import c,time,logging; logging.disable(50)
from config.llm import make_config,build_chat_model,build_embeddings
from config import settings
cfg=make_config("openrouter","","sk-AAAAAAAAAAAAAAAA-alice0000001")
for code,h in [(401,{}),(404,{}),(429,{}),(429,{"retry-after":"0"}),(500,{}),(429,{"retry-after":"20"})]:
    c.ctl({"other":[{"status":code,"headers":h,"loop":True}]}); t=time.time()
    m=build_chat_model(cfg)
    try: settings.invoke_llm_with_retry(m,"hi")
    except Exception as e: print(code,h,type(e).__name__,"attempts",len(c.log()),"secs %.1f"%(time.time()-t),flush=True)
print("timeouts chat",m.root_client.timeout,"retries",m.root_client.max_retries,"emb",build_embeddings(cfg).client._client.timeout)
