"""Two browser sessions: progress cross-talk and history overwrite."""
from common import *
def topics(): return [h["topic"] for h in history()]
def activity(p): return p.locator(".ara-log").first.inner_text() if p.locator(".ara-log").count() else ""
def side_count(p): return p.locator('[data-testid="stSidebar"] .stButton').count()

print("== A concurrent research in two tabs")
reset_fake(); clear_history()
with browser() as c1:
    c2 = c1.browser.new_context(viewport={"width": 1440, "height": 900})
    a = open_app(c1); b = open_app(c2)
    script([dict(content="thought-for-first-call", sleep=5)])           # only A's supervisor is slow
    chat(a, "PRIVATE-A salary review", wait=False); time.sleep(1.5)
    script([dict(content="thought-B-supervisor", sleep=9)])
    chat(b, "topic-B", wait=False); time.sleep(20); idle(a); idle(b)
    for n, p in (("A", a), ("B", b)):
        p.get_by_text("Agent activity log").click(); time.sleep(1)
        print(f"-- tab {n} activity log:\n{activity(p)}")
        shot(p, f"13_tab{n}")
    print("history topics:", topics())
    a.reload(); a.wait_for_selector('[data-testid="stChatInput"] textarea'); idle(a)
    print("A sidebar after reload:", a.locator('[data-testid="stSidebar"] .stButton').all_inner_texts())

print("== B sequential saves from two already-open tabs")
reset_fake(); clear_history()
with browser() as c1:
    c2 = c1.browser.new_context(viewport={"width": 1440, "height": 900})
    a = open_app(c1); b = open_app(c2)
    chat(a, "made in tab A"); print("after A:", topics())
    chat(b, "made in tab B"); print("after B:", topics())

print("== C delete-all in one tab, then edit in the other")
reset_fake(); seed()
with browser() as c1:
    c2 = c1.browser.new_context(viewport={"width": 1440, "height": 900})
    a = open_app(c1); b = open_app(c2)
    open_chat(b)
    click(a, "Delete all chats"); print("after A delete all:", topics())
    script([edit_reply(BASE + " x")]); chat(b, "tweak"); print("after B edit:", topics())
