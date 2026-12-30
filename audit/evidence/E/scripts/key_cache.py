"""Sequential runs, different UI keys, one process: which key do embedding calls carry?"""
import collections, shutil
from common import *
import patch_llm  # noqa
from config.llm import make_config
import agents.research_graph as rg

shutil.rmtree("chroma_db", ignore_errors=True)

def run(user, **m):
    reset()
    mode(researcher_tools=[{"name": "web_scraper", "args": {"url": FAKE + "/page?kb=4&tag={topic}"}}],
         reporter_tools=True, **m)
    try:
        rg.run_research(f"T-{user}", llm_config=make_config("openrouter", "m", f"sk-{user}-key-000000000000"))
        res = "ok"
    except Exception as exc:
        res = type(exc).__name__
    c = collections.Counter((r["kind"], r["key"].split("-")[1]) for r in reqlog())
    print(f"run by {user}: result={res} requests={dict(c)}")

run("alice")
run("bob")
print("-- alice revokes her key; bob uses his own valid key --")
run("bob", reject_keys=["sk-alice-key-000000000000"])
run("bob", reject_keys=["sk-alice-key-000000000000"])
