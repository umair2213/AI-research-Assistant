"""Streamlit (run_app.py, fake LLM): two tabs at once; tab closed mid-run; SIGTERM mid-run."""
import json, os, subprocess, time, urllib.request, re, shutil, signal, collections
from playwright.sync_api import sync_playwright
from common import mode, reset, reqlog, FAKE
S = "/tmp/claude-1000/s/196745769850/scratchpad"; D = S + "/agents/E"; APP = D + "/app"
HIST = APP + "/sessions/history.json"
shutil.rmtree(APP + "/sessions", ignore_errors=True); shutil.rmtree(APP + "/chroma_db", ignore_errors=True)
slog = open(D + "/results/ui_server.log", "w")

def start():
    p = subprocess.Popen([S + "/venv/bin/streamlit", "run", S + "/harness/run_app.py", "--server.headless", "true",
        "--server.address", "127.0.0.1", "--server.port", "8621", "--browser.gatherUsageStats", "false"],
        cwd=APP, env={**os.environ, "APP_DIR": APP, "FAKE_LLM_URL": FAKE + "/v1", "LOG_LEVEL": "INFO"}, stdout=slog, stderr=slog)
    while True:
        try:
            urllib.request.urlopen("http://127.0.0.1:8621/_stcore/health", timeout=1); return p
        except Exception:
            time.sleep(0.2)

def hist():
    try:
        return [d["topic"] for d in json.load(open(HIST))]
    except OSError:
        return []

def open_tab(b):
    pg = b.new_context(viewport={"width": 1280, "height": 1000}).new_page()
    pg.goto("http://127.0.0.1:8621"); pg.wait_for_selector('[data-testid="stChatInput"] textarea', timeout=30000)
    return pg

def submit(pg, topic):
    ta = pg.locator('[data-testid="stChatInput"] textarea'); ta.fill(topic); ta.press("Enter")

def activity(pg):
    loc = pg.locator(".ara-log")
    return loc.first.inner_text() if loc.count() else ""

tools = [{"name": "web_scraper", "args": {"url": FAKE + "/page?kb=4&tag={topic}"}}]
p = start()
try:
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        reset(); mode()
        a = open_tab(b); submit(a, "WARMUP"); a.wait_for_selector("text=Research report", timeout=60000)

        print("== two users, overlapping runs ==")
        reset(); mode(delay=3, researcher_tools=tools)
        a, c = open_tab(b), open_tab(b)
        submit(a, "ALICE-SECRET-TOPIC"); time.sleep(2); submit(c, "BOB-TOPIC")
        time.sleep(7)
        for name, pg in (("alice", a), ("bob", c)):
            txt = activity(pg)
            print(f"  {name}'s activity panel: lines={len(txt.splitlines())} mentions ALICE={txt.count('ALICE-SECRET-TOPIC')} BOB={txt.count('BOB-TOPIC')}")
            pg.screenshot(path=D + f"/results/two_tabs_{name}_live.png")
        a.wait_for_selector("text=Research report", timeout=90000); c.wait_for_selector("text=Research report", timeout=90000)
        time.sleep(1)
        print("  saved history after both finished:", hist())

        print("== tab closed (or page reloaded) mid-run ==")
        reset(); mode(delay=4, researcher_tools=tools)
        d = open_tab(b); submit(d, "CLOSED-TAB-TOPIC"); time.sleep(3); d.context.close()
        time.sleep(25)
        print("  LLM calls made after closing:", sum(1 for r in reqlog() if r["kind"] == "chat"), "(full run = 4)")
        print("  saved history:", hist())

        print("== SIGTERM while a run is in progress ==")
        reset(); mode(delay=15)
        e = open_tab(b); submit(e, "SHUTDOWN-TOPIC"); time.sleep(3)
        t = time.time(); p.send_signal(signal.SIGTERM)
        p.wait(timeout=60)
        print(f"  server exited rc={p.returncode} after {time.time()-t:.1f}s; history={hist()}")
        b.close()
finally:
    if p.poll() is None:
        p.kill()
