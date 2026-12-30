"""How wide is the first-use race, and does the process recover afterwards? Also 2-process concurrent writers."""
import os, sys, threading, time, logging, subprocess, collections; logging.disable(logging.CRITICAL)
import common
common.load_app()
from config import settings
from config.llm import make_config, use_config
import rag.retriever as R
cfg = make_config("openrouter", "", "sk-FAKE-one-000000000")

def ingest(tag, errs):
    try:
        with use_config(cfg): R.DocumentIngester().ingest(f"{tag} text " * 30, tag)
    except Exception as e: errs.append(type(e).__name__)

if sys.argv[1] == "stagger":
    delay = float(sys.argv[2]); errs = []
    a = threading.Thread(target=ingest, args=("a", errs)); b = threading.Thread(target=ingest, args=("b", errs))
    a.start(); time.sleep(delay); b.start(); a.join(); b.join()
    later = []; ingest("later", later); R._vector_stores.clear(); ingest("later2", later)
    print(f"delay={delay}s first-use errors={len(errs)} later-errors={later}")
elif sys.argv[1] == "writer":
    with use_config(cfg):
        s = R.get_vector_store(); e = 0
        for i in range(150):
            try: s.add_texts([f"{sys.argv[2]} row {i}"], ids=[f"{sys.argv[2]}-{i}"])
            except Exception as ex: e += 1; last = f"{type(ex).__name__}: {str(ex)[:90]}"
        print(sys.argv[2], "write errors:", e, last if e else "")
elif sys.argv[1] == "multi":
    env = dict(os.environ, C_CHROMA=settings.CHROMA_PERSIST_DIR)
    with use_config(cfg): R.get_vector_store().add_texts(["seed"], ids=["seed"])
    ps = [subprocess.Popen([sys.executable, __file__, "writer", t], env=env, stderr=subprocess.DEVNULL) for t in "ABC"]
    print("exit codes:", [p.wait() for p in ps])
    subprocess.run([sys.executable, __file__, "verify"], env=env, stderr=subprocess.DEVNULL)
elif sys.argv[1] == "verify":
    with use_config(cfg):
        s = R.get_vector_store()
        try:
            print("rows:", s._collection.count(), "of 451; search returns", len(s.similarity_search("row", k=1000)))
        except Exception as ex: print("verify:", type(ex).__name__, str(ex)[:150])
