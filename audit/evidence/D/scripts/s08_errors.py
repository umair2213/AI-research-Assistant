from common import *
def err(p): 
    loc = p.locator('[data-testid="stAlert"]'); return [a.inner_text() for a in loc.all()]
def research(p, topic, items):
    reset_fake(); script(items); t = time.time(); chat(p, topic); 
    print(f"   took {time.time()-t:.1f}s | LLM requests: {len(chat_calls())} | alerts: {err(p)}")
with browser() as c:
    clear_history(); p = open_app(c)
    print("== 401 bad key");       research(p, "bad key topic", [{"status": 401, "message": "Incorrect API key provided", "loop": True}])
    shot(p, "14_err_401")
    print("   suggestions visible:", "TRY ONE OF THESE" in text(p).upper(), "| retry button:", p.get_by_role("button", name="Retry").count(),
          "| chat box keeps topic:", repr(p.locator('[data-testid="stChatInput"] textarea').input_value()), "| history:", len(history()))
    print("== 429 rate limit");    research(p, "rate topic", [{"status": 429, "message": "Rate limit exceeded", "loop": True}])
    shot(p, "15_err_429")
    print("== 404 unknown model"); research(p, "model topic", [{"status": 404, "message": "model not found", "loop": True}])
    print("== failure at reporter stage (research work lost?)")
    research(p, "late failure topic", [{}, {}, {"status": 400, "message": "context length exceeded"}, {"status": 400, "message": "context length exceeded"}, {"status": 400, "loop": True, "message": "context length exceeded"}])
    print("== empty report from model")
    research(p, "empty answer topic", [{}, {}, {"content": ""}])
    print("   report area:", report_box(p)[-200:].replace("\n", " | "), "| history:", [(h['topic'], h['report'][:80]) for h in history()])
    shot(p, "16_empty_report")
    print("== success after error clears alert")
    research(p, "New chat first", [])
    print("== provider without key")
    click(p, "New chat"); 
    p.locator('[data-testid="stSelectbox"]').click(); p.get_by_role("option", name="OpenAI").click(); time.sleep(.8); idle(p)
    print("   model field:", p.get_by_label("Model ID").input_value(), "| caption:", [t for t in p.locator('[data-testid="stCaptionContainer"]').all_inner_texts()][:1])
    research(p, "my carefully typed long topic", [])
    print("   topic still in input:", repr(p.locator('[data-testid="stChatInput"] textarea').input_value()), "| topic visible on page:", "carefully typed" in text(p))
    shot(p, "17_nokey")
    print("   alert still there after switching provider back:", end=" ")
    p.locator('[data-testid="stSelectbox"]').click(); p.get_by_role("option", name="OpenRouter").click(); time.sleep(.8); idle(p); print(err(p))
    print("== UI key + custom model used, and not persisted")
    p.get_by_label("API key").fill("sk-or-v1-uitypedkey1234567890"); p.get_by_label("API key").press("Enter"); time.sleep(.5); idle(p)
    p.get_by_label("Model ID").fill("my/custom-model"); p.get_by_label("Model ID").press("Enter"); time.sleep(.5); idle(p)
    research(p, "custom topic", [])
    print("   models used:", {e["body"]["model"] for e in chat_calls()}, "| key in history file:", "uitypedkey" in HIST.read_text(), "| key in st.log:", "uitypedkey" in (D/"st.log").read_text())
    print("== edit with 500 error")
    reset_fake(); script([{"status": 500, "message": "boom upstream", "loop": True}]); t=time.time(); chat(p, "shorten it", wait=False); time.sleep(2); shot(p, "18_edit_pending", full=False); idle(p, timeout=120)
    print(f"   took {time.time()-t:.1f}s requests={len(chat_calls())} thread={thread(p)[-1]!r}")
