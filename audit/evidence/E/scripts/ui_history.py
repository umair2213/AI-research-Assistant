"""Two tabs open before either finishes a run: whose chats survive in sessions/history.json?"""
import json, shutil, time
exec(open("/tmp/claude-1000/s/196745769850/scratchpad/agents/E/scripts/ui_reliability.py").read().split("tools = [")[0])
p = start()
try:
    with sync_playwright() as pw:
        b = pw.chromium.launch(); reset(); mode()
        def run(pg, topic):
            submit(pg, topic); pg.locator(".ara-chip", has_text=topic).wait_for(timeout=90000); time.sleep(1)
            print(f"after '{topic}' finished, history.json = {hist()}")
        a = open_tab(b); run(a, "WARMUP")
        t1 = open_tab(b); t2 = open_tab(b)          # both load history = [WARMUP]
        run(t1, "USER1-FIRST")
        run(t2, "USER2-SECOND")                     # sequential, not even concurrent
        t3 = open_tab(b); t3.wait_for_timeout(1500)
        print("a new tab lists:", [x for x in ("WARMUP", "USER1-FIRST", "USER2-SECOND") if t3.locator('[data-testid="stSidebar"] button', has_text=x).count()])
        b.close()
finally:
    p.terminate(); p.wait(timeout=30)
