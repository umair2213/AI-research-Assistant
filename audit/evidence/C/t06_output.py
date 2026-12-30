"""C-13/14: output/ filename collisions, long topics, topics with '/', CLI claim, partial files."""
import os, shutil, logging, sys, io, threading
logging.disable(logging.CRITICAL)
import common
common.load_app()
from tools.custom_tools import SaveReportTool
os.chdir(common.DATA)
t = SaveReportTool()
r1 = t._run("report by user A", "AI agents"); r2 = t._run("report by user B", "AI agents")
print("same topic, same second ->", r1, "|", r2); print("   files:", os.listdir("output"), "content:", open("output/"+os.listdir("output")[0]).read())
p = "Comparison of retrieval augmented generation and "
a = t._run("A", p + "fine tuning"); b = t._run("B", p + "long context")
print("different topics sharing 40 chars ->", a == b, a)
for label, topic in [("slash", "CI/CD pipelines"), ("nul", "a\x00b"), ("emoji x40", "\U0001F600"*40)]:
    try: print(label, "->", t._run("x", topic))
    except Exception as e: print(label, "-> raised", type(e).__name__, str(e)[:80])
shutil.rmtree("output")
try: t._run("abc \ud800 def", "surrogate")
except Exception as e: print("surrogate content raised", type(e).__name__, "; left behind:", [(f, os.path.getsize("output/"+f)) for f in os.listdir("output")])

print("\n-- CLI says report saved even when nothing was saved --")
shutil.rmtree("output", ignore_errors=True)
common.reset()
from main import run
run("owls")
print("output/ exists:", os.path.exists("output"))
