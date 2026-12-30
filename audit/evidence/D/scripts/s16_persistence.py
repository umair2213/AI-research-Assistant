from common import *
with browser() as c:
    print("== corrupt history file")
    reset_fake(); clear_history(); HIST.parent.mkdir(); good = json.dumps([{"topic":"precious","report":"r"}]*5); HIST.write_text(good[:-10])
    p = open_app(c); print("   alerts:", p.locator('[data-testid="stAlert"]').count(), "| empty notice:", "No saved chats yet" in text(p,'[data-testid="stSidebarUserContent"]'))
    chat(p, "new one"); print("   file after one research:", [h["topic"] for h in history()], "| backup files:", [f.name for f in HIST.parent.iterdir()])
    print("== 50-chat cap")
    clear_history(); HIST.parent.mkdir(); HIST.write_text(json.dumps([{"topic":f"chat-{i:02d}","report":"r"} for i in range(50)]))
    p.reload(); p.wait_for_selector('[data-testid="stChatInput"] textarea'); idle(p); chat(p, "number 51")
    t=[h["topic"] for h in history()]; print("   count:", len(t), "first:", t[0], "| chat-00 still there:", "chat-00" in t, "| warning shown:", p.locator('[data-testid="stAlert"]').count())
    print("== unwritable sessions dir")
    import os
    clear_history(); HIST.parent.mkdir(); os.chmod(HIST.parent, 0o500)
    try:
        p.reload(); p.wait_for_selector('[data-testid="stChatInput"] textarea'); idle(p); chat(p, "will not persist")
        print("   sidebar lists it:", p.get_by_role("button", name="will not persist").count(), "| file exists:", HIST.exists(), "| warning shown:", p.locator('[data-testid="stAlert"]').count())
    finally:
        os.chmod(HIST.parent, 0o700)
