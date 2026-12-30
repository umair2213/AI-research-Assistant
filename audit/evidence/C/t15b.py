import sys, threading, time, logging, traceback; logging.disable(logging.CRITICAL)
import common
common.load_app()
from config.llm import make_config, use_config
import rag.retriever as R
cfg = make_config("openrouter", "", "sk-FAKE-one-000000000")
t0 = time.time()
def ingest(tag):
    s = time.time()-t0
    try:
        with use_config(cfg): R.DocumentIngester().ingest(f"{tag} text " * 30, tag)
        print(f"{tag}: start {s:.2f} end {time.time()-t0:.2f} ok")
    except Exception as e:
        tb = traceback.extract_tb(e.__traceback__)[-1]
        print(f"{tag}: start {s:.2f} end {time.time()-t0:.2f} {type(e).__name__} {str(e)[-60:]} @ {tb.filename.split('site-packages/')[-1]}:{tb.lineno}")
delay = float(sys.argv[1])
a = threading.Thread(target=ingest, args=("a",)); a.start()
if delay >= 0:
    time.sleep(delay); b = threading.Thread(target=ingest, args=("b",)); b.start(); b.join()
a.join()
ingest("after")
