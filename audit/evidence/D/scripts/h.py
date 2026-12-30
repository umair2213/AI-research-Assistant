"""Shared Playwright helpers. Requires fake LLM :8761 and the app on :8611."""
import json, shutil, time, urllib.request
from contextlib import contextmanager
from pathlib import Path
from playwright.sync_api import sync_playwright

D = Path(__file__).resolve().parent.parent
APP = D / "app"
SHOTS = D / "shots"
URL = "http://127.0.0.1:8611/"
FAKE = "http://127.0.0.1:8761"
HIST = APP / "sessions" / "history.json"

def script(items):
    urllib.request.urlopen(urllib.request.Request(FAKE + "/_script", data=json.dumps(items).encode(), method="POST")).read()

def reset_fake():
    urllib.request.urlopen(urllib.request.Request(FAKE + "/_reset", data=b"null", method="POST")).read()

def fake_log():
    return json.load(urllib.request.urlopen(FAKE + "/_log"))

def chat_calls():
    return [e for e in fake_log() if "body" in e]

def clear_history():
    shutil.rmtree(APP / "sessions", ignore_errors=True)

def history():
    return json.loads(HIST.read_text()) if HIST.exists() else []

def idle(page, settle=1.2, timeout=60):
    """Wait until Streamlit has stopped rerunning."""
    end = time.time() + timeout
    quiet = None
    while time.time() < end:
        busy = page.locator('[data-testid="stStatusWidget"]').count() > 0 and \
               page.locator('[data-testid="stStatusWidget"]').first.is_visible()
        busy = busy or page.locator('[data-stale="true"]').count() > 0
        if busy:
            quiet = None
        else:
            quiet = quiet or time.time()
            if time.time() - quiet >= settle:
                return
        time.sleep(0.2)
    print("!! idle() timed out")

@contextmanager
def browser(**ctx):
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx.setdefault("viewport", {"width": 1440, "height": 900})
        c = b.new_context(accept_downloads=True, **ctx)
        yield c
        b.close()

def open_app(c, errors=None):
    page = c.new_page()
    if errors is not None:
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.goto(URL)
    page.wait_for_selector('[data-testid="stChatInput"] textarea', timeout=60000)
    idle(page)
    return page

def chat(page, text, wait=True):
    box = page.locator('[data-testid="stChatInput"] textarea')
    box.fill(text)
    box.press("Enter")
    if wait:
        time.sleep(0.8)
        idle(page)

def shot(page, name, full=True):
    if full:
        h = page.evaluate("""() => { const m = document.querySelector('[data-testid="stMainBlockContainer"]');
            return m ? m.scrollHeight : document.body.scrollHeight }""")
        vp = page.viewport_size
        page.set_viewport_size({"width": vp["width"], "height": min(max(vp["height"], int(h) + 40), 4000)})
        time.sleep(1.0)
        page.screenshot(path=str(SHOTS / f"{name}.png"))
        page.set_viewport_size(vp)
    else:
        page.screenshot(path=str(SHOTS / f"{name}.png"))
    print("shot", SHOTS / f"{name}.png")

def text(page, sel='[data-testid="stMainBlockContainer"]'):
    return page.locator(sel).first.inner_text()
