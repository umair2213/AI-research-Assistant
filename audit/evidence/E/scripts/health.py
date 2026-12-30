"""`streamlit run main.py` with a bad env value: health endpoint vs what the user sees."""
import os, subprocess, sys, time, urllib.request
from playwright.sync_api import sync_playwright
S = "/tmp/claude-1000/s/196745769850/scratchpad"; D = S + "/agents/E"
for label, extra in [("MAX_RAG_CHUNKS=eight", {"MAX_RAG_CHUNKS": "eight"}), ("OPENROUTER_API_KEY= (no key)", {"OPENROUTER_API_KEY": ""})]:
    log = open(D + "/results/health_server.log", "w")
    p = subprocess.Popen([S + "/venv/bin/streamlit", "run", "main.py", "--server.headless", "true",
        "--server.address", "127.0.0.1", "--server.port", "8621", "--browser.gatherUsageStats", "false"],
        cwd=D + "/app", env={**os.environ, **extra}, stdout=log, stderr=log)
    try:
        t = time.time()
        while True:
            try:
                h = urllib.request.urlopen("http://127.0.0.1:8621/_stcore/health", timeout=1).read(); break
            except Exception:
                time.sleep(0.1)
        print(f"[{label}] health after {time.time()-t:.1f}s: {h!r}")
        with sync_playwright() as pw:
            b = pw.chromium.launch(); pg = b.new_page(viewport={"width": 1280, "height": 800})
            pg.goto("http://127.0.0.1:8621"); pg.wait_for_timeout(7000)
            exc = pg.locator('[data-testid="stException"]')
            if exc.count():
                txt = exc.first.inner_text()
                print("  page shows exception:", txt.replace("\n", " | ")[:420])
                print("  server file path visible in browser:", D in txt)
            else:
                print("  no exception box; page renders:", pg.locator("h1").first.inner_text())
            pg.screenshot(path=D + f"/results/health_{'bad' if 'CHUNKS' in label else 'nokey'}.png")
            b.close()
        print("  health still:", urllib.request.urlopen("http://127.0.0.1:8621/_stcore/health", timeout=2).read())
    finally:
        p.terminate(); p.wait(timeout=20)
