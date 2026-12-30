"""C-07/08/09: real UI code (streamlit AppTest) with two browser sessions sharing sessions/history.json."""
import json, os, sys, tempfile, logging
logging.disable(logging.CRITICAL)
here = os.path.dirname(os.path.abspath(__file__))
os.environ["C_DIR"] = here
import common
os.environ["C_HIST"] = os.path.join(common.DATA, "sessions", "history.json")
from streamlit.testing.v1 import AppTest
H = os.environ["C_HIST"]

def session():
    at = AppTest.from_file(os.path.join(here, "t04_wrapper.py"), default_timeout=60)
    at.run(); return at

def research(at, topic):
    at.chat_input[0].set_value(topic).run()
    assert not at.exception, at.exception
    return at

def on_disk():
    try: return [d["topic"] for d in json.load(open(H))]
    except Exception as e: return f"<{type(e).__name__}>"

def chats(at): return [b.label.split("\n")[0] for b in at.sidebar.button if (b.key or "").startswith("hist_")]

common.reset()
alice, bob = session(), session()          # both opened before anything is saved
research(alice, "alice topic")
print("after Alice's research  disk:", on_disk())
research(bob, "bob topic")
print("after Bob's research    disk:", on_disk(), "  <- Alice's saved chat is gone")
carol = session()
print("new visitor Carol sees sidebar:", chats(carol), "and can open/delete it")

print("\n-- delete-all vs stale session --")
os.remove(H); s1 = session(); research(s1, "secret project"); s2 = session()
s1.button(key="clear_hist").click().run()
print("after s1 'Delete all chats'  disk:", on_disk())
research(s2, "unrelated")
print("after s2 saves anything      disk:", on_disk(), " <- deleted chat is back")

print("\n-- corrupt history file --")
s = session()
research(s, "one"); research_ok = on_disk()
# new chat then second research so there are two entries
s.button(key="new_research").click().run(); research(s, "two")
print("disk:", on_disk())
raw = open(H).read(); open(H, "w").write(raw[:-20])     # truncated file (crash/disk-full/manual edit)
s3 = session()
print("open with truncated file: sidebar=", chats(s3), "errors shown:", [e.value for e in s3.error], "warnings:", [w.value for w in s3.warning])
research(s3, "three")
print("after next research disk:", on_disk(), " files:", os.listdir(os.path.dirname(H)))

print("\n-- wrong-typed entry --")
json.dump([{"topic": 123, "report": "r"}], open(H, "w"))
s4 = session()
print("topic is int ->", "UI CRASH: " + s4.exception[0].message[:100] if s4.exception else "handled")

print("\n-- save failure is silent --")
os.remove(H); os.chmod(os.path.dirname(H), 0o500)
s5 = session(); research(s5, "not saved")
print("sidebar:", chats(s5), "errors:", [e.value for e in s5.error], "warnings:", [w.value for w in s5.warning], "disk exists:", os.path.exists(H))
os.chmod(os.path.dirname(H), 0o700)
