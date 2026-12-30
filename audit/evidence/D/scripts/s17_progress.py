from common import *
TC = {"tool_calls": [{"name": "rag_retriever", "args": {"query": "vector databases"}}]}
with browser() as c:
    reset_fake(); clear_history(); p = open_app(c)
    print("== long activity log: does the box follow the newest line?")
    script([{}] + [dict(TC, content=f"step {i} thinking") for i in range(10)] + [{"sleep": 12, "content": "done researching"}])
    chat(p, "long run", wait=False); time.sleep(8)
    print("   log box:", p.evaluate("() => { const e=document.querySelector('.ara-log'); return {scrollTop:e.scrollTop, scrollHeight:e.scrollHeight, clientHeight:e.clientHeight, lines:e.querySelectorAll('.ara-log-line').length} }"))
    shot(p, "33_long_log", full=False); time.sleep(15); idle(p)
    print("== rate-limited run: anything shown to the user while retrying?")
    newchat(p); reset_fake(); script([{"status": 429, "message": "Rate limit exceeded", "loop": True}])
    chat(p, "rate limited", wait=False); time.sleep(18)
    print("   activity:", p.locator(".ara-log").first.inner_text().replace("\n", " | "), "| requests so far:", len(chat_calls()))
    time.sleep(16); idle(p)
    print("== model never stops calling tools")
    newchat(p); reset_fake(); script([{}, dict(TC, loop=True)]); t=time.time()
    chat(p, "looping model"); idle(p, timeout=120)
    print(f"   took {time.time()-t:.0f}s llm_calls={len(chat_calls())} alerts={[a.inner_text() for a in p.locator('[data-testid=\"stAlert\"]').all()]}")
    shot(p, "34_recursion")
