"""Run the UI from the fresh clone (no .streamlit/config.toml). argv[1]=label; extra PYTHONPATH via env."""
import os, subprocess, sys, time, urllib.request
from playwright.sync_api import sync_playwright
from common import mode, reset, FAKE
S = "/tmp/claude-1000/s/196745769850/scratchpad"; D = S + "/agents/E"; APP = D + "/clone"
label = sys.argv[1]
mode()
env = {**os.environ, "APP_DIR": APP, "FAKE_LLM_URL": FAKE + "/v1"}
env.pop("PYTHONPATH", None)
if os.environ.get("EXTRA_PP"):
    env["PYTHONPATH"] = os.environ["EXTRA_PP"]
log = open(D + f"/results/{label}_server.log", "w")
p = subprocess.Popen([D + "/freshvenv/bin/python", "-m", "streamlit", "run", S + "/harness/run_app.py", "--server.headless", "true",
    "--server.address", "127.0.0.1", "--server.port", "8621", "--browser.gatherUsageStats", "false", "--global.developmentMode", "false"],
    cwd=APP, env=env, stdout=log, stderr=log)
try:
    for _ in range(150):
        if p.poll() is not None:
            sys.exit(f"[{label}] server exited: see results/{label}_server.log")
        try:
            urllib.request.urlopen("http://127.0.0.1:8621/_stcore/health", timeout=1); break
        except Exception:
            time.sleep(0.2)
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        schemes = ["dark"] if label == "theme" else ["light"]
        for scheme in schemes:
            pg = b.new_context(viewport={"width": 1280, "height": 900}, color_scheme=scheme).new_page()
            pg.goto("http://127.0.0.1:8621"); pg.wait_for_timeout(8000)
            exc = pg.locator('[data-testid="stException"]')
            if exc.count():
                print(f"[{label}] page shows:", exc.first.inner_text().replace("\n", " | ")[:200])
            else:
                ta = pg.locator('[data-testid="stChatInput"] textarea'); ta.fill("Theme check"); ta.press("Enter")
                pg.locator(".ara-chip").wait_for(timeout=60000); pg.wait_for_timeout(1500)
                pg.locator('[data-testid="stSidebar"]').wait_for()
                print(f"[{label}] run completed in {scheme} scheme")
            pg.screenshot(path=D + f"/results/{label}_{scheme}.png")
        b.close()
finally:
    p.terminate(); p.wait(timeout=30)
