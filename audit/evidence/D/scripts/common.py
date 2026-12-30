from h import *
BASE = "# Seed report\n\n## Summary\nseed summary line\n\n## Key Findings\n- finding one\n\n## Future Outlook\nfuture text"
def seed(extra=()):
    """History with one chat (plus extras) so edit tests need no research run."""
    clear_history(); HIST.parent.mkdir(exist_ok=True)
    items = [{"topic": "Seed topic", "report": BASE, "log": [], "ts": "Jan 01 · 10:00", "chat": [], "versions": []}]
    HIST.write_text(json.dumps(list(extra) + items))
def click(p, name, exact=True):
    p.get_by_role("button", name=name, exact=exact).first.click(); time.sleep(0.6); idle(p)
def open_chat(p, topic="Seed topic"):
    p.get_by_role("button", name=topic).first.click(); time.sleep(0.6); idle(p)
def edit_reply(report, summary="Done."):
    return {"content": f"<summary>{summary}</summary>\n<report>\n{report}\n</report>"}
def thread(p):
    return [m.inner_text() for m in p.locator('[data-testid="stChatMessage"]').all()]
def report_box(p):
    return p.locator('[data-testid="stMainBlockContainer"]').inner_text().split("Download report")[0]
def newchat(p):
    p.locator(".st-key-new_chat button").click(); time.sleep(0.6); idle(p)
