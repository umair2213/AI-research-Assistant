"""Refresh, keypress, and Stop button during a research run."""
from common import *
SLOW = [dict(content="slow supervisor", sleep=4), dict(content="slow researcher", sleep=4), dict(content="# Final report\nbody", sleep=4)]
def toolbar(p): return p.locator('[data-testid="stStatusWidget"]').all_inner_texts()

print("== A refresh mid-run")
reset_fake(); clear_history()
with browser() as c:
    p = open_app(c); script(SLOW); chat(p, "Refresh topic", wait=False); time.sleep(2)
    shot(p, "11_running", full=False)
    print("   status widget:", toolbar(p), "| Stop button visible:", p.get_by_role("button", name="Stop").count())
    print("   chat input disabled:", p.locator('[data-testid="stChatInput"] textarea').is_disabled(),
          "| sidebar New chat disabled:", p.get_by_role("button", name="New chat").first.is_disabled(),
          "| any cancel button:", p.get_by_role("button", name="Cancel").count())
    p.reload(); p.wait_for_selector('[data-testid="stChatInput"] textarea'); idle(p)
    print("   right after reload: shows researching:", "Researching" in text(p))
    time.sleep(16); p.reload(); p.wait_for_selector('[data-testid="stChatInput"] textarea'); idle(p)
    print("   LLM calls after waiting:", len(chat_calls()), "| history entries:", len(history()), "| sidebar has topic:", p.get_by_role("button", name="Refresh topic").count())

print("== B press 'r' mid-run")
reset_fake(); clear_history()
with browser() as c:
    p = open_app(c); script(SLOW + SLOW); chat(p, "Rerun topic", wait=False); time.sleep(2)
    p.locator("h1").first.click(); p.keyboard.press("r"); time.sleep(30); idle(p)
    sup = sum(1 for e in chat_calls() if "supervisor of a multi-agent" in e["body"]["messages"][0]["content"])
    print("   pipelines started (supervisor calls):", sup, "| total LLM calls:", len(chat_calls()), "| history entries:", len(history()))

print("== C click Stop mid-run")
reset_fake(); clear_history()
with browser() as c:
    p = open_app(c); script(SLOW + SLOW); chat(p, "Stop topic", wait=False); time.sleep(2)
    stop = p.get_by_role("button", name="Stop")
    if stop.count():
        stop.first.click(); time.sleep(25); idle(p)
        print("   after Stop: still 'Researching':", "Researching" in text(p), "| input disabled:", p.locator('[data-testid="stChatInput"] textarea').is_disabled(),
              "| LLM calls:", len(chat_calls()), "| history:", len(history()))
        shot(p, "12_after_stop", full=False)
        p.get_by_role("button", name="New chat").first.is_enabled() and print("   New chat enabled")
        print("   New chat enabled:", p.get_by_role("button", name="New chat").first.is_enabled())
        reset_fake(); script([]); p.keyboard.press("Escape"); p.locator("h1").first.click(); p.keyboard.press("r"); time.sleep(6); idle(p)
        print("   after another rerun: LLM calls", len(chat_calls()), "| history:", len(history()))
