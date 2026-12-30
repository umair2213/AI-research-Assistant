"""C-xx: chroma concurrency (first-use race, multi-process), corruption and recovery, growth on disk."""
import os, sys, glob, shutil, subprocess, threading, time, logging, collections; logging.disable(logging.CRITICAL)
import common
common.load_app()
from config import settings
from config.llm import make_config, use_config
import rag.retriever as R

mode = sys.argv[1]
cfg = make_config("openrouter", "", "sk-FAKE-one-000000000")

if mode == "race":            # N sessions start research at the same moment in a fresh process
    errs = []
    bar = threading.Barrier(2)
    def go(i):
        try:
            with use_config(cfg):
                bar.wait(); R.DocumentIngester().ingest(f"worker {i} text " * 30, f"w{i}")
        except Exception as e:
            errs.append(f"{type(e).__name__}: {str(e)[:110]}")
    ts = [threading.Thread(target=go, args=(i,)) for i in range(2)]
    [t.start() for t in ts]; [t.join() for t in ts]
    print(len(errs), collections.Counter(errs).most_common(3) if errs else "")
elif mode == "add":
    with use_config(cfg): R.DocumentIngester().ingest(sys.argv[2] * 30, sys.argv[2])
elif mode == "multiproc":     # long-running UI process while the CLI writes
    os.environ["C_CHROMA"] = settings.CHROMA_PERSIST_DIR  # children share this process's store
    with use_config(cfg):
        R.DocumentIngester().ingest("ui-process-text " * 30, "ui")
        R.RAGRetrieverTool()._run("x")
        subprocess.run([sys.executable, __file__, "add", "cli-process-text "], check=True, capture_output=True)
        seen = "cli-process-text" in R.RAGRetrieverTool()._run("cli-process-text")
        print("UI process sees CLI process's write:", seen)
        R.DocumentIngester().ingest("ui-process-second " * 30, "ui2")
        print("count in UI process:", R.get_vector_store()._collection.count())
    subprocess.run([sys.executable, __file__, "count"], check=True)
elif mode == "count":
    with use_config(cfg):
        print("count in fresh process:", R.get_vector_store()._collection.count())
elif mode == "kill":          # process killed while ingesting, then reopened
    with use_config(cfg):
        for i in range(100000): R.DocumentIngester().ingest(f"row {i} " * 2000, "k")
elif mode == "open":
    with use_config(cfg):
        try:
            n = R.get_vector_store()._collection.count()
            R.DocumentIngester().ingest("after " * 50, "after"); r = R.RAGRetrieverTool()._run("after")
            print("  OK count=", n)
        except BaseException as e:
            print(f"  {type(e).__name__}: {str(e)[:150]}")
elif mode == "growth":
    with use_config(cfg):
        import random
        for run in range(1, 61):
            text = " ".join(random.choice("alpha beta gamma delta epsilon".split()) for _ in range(5000))
            R.DocumentIngester().ingest(text, "g")
            if run in (1, 20, 60):
                size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(settings.CHROMA_PERSIST_DIR) for f in fs)
                print(f"after {run:2d} runs (~30k chars each, 64-dim fake vectors): chunks={R.get_vector_store()._collection.count()} disk={size/1e6:.1f} MB")
