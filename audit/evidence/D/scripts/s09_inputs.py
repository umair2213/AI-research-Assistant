from common import *
errs=[]
def one(p, label, topic, shotname=None):
    reset_fake(); newchat(p); chat(p, topic)
    calls = chat_calls()
    print(f"== {label}: llm_calls={len(calls)} history={len(history())}", end="")
    if calls:
        print(f" prompt_chars={sum(len(m['content'] or '') for m in calls[0]['body']['messages'])}", end="")
        dl = p.get_by_role("button", name="Download report (.md)")
        if dl.count():
            with p.expect_download() as d: dl.click()
            print(f" download_name={d.value.suggested_filename!r}", end=""); idle(p)
    print()
    print("   chip:", repr(p.locator(".ara-chip").first.inner_text()[:100]) if p.locator(".ara-chip").count() else None,
          "| alerts:", [a.inner_text()[:100] for a in p.locator('[data-testid="stAlert"]').all()])
    if shotname: shot(p, shotname)
with browser() as c:
    clear_history(); p = open_app(c, errs)
    one(p, "whitespace only", "     ")
    box = p.locator('[data-testid="stChatInput"] textarea')
    print("   submit disabled with empty:", (box.fill(""), p.locator('[data-testid="stChatInputSubmitButton"]').is_disabled())[1])
    one(p, "unicode/RTL/emoji", "量子コンピューティング 🚀 مرحبا Ünïcödé", "19_unicode")
    one(p, "markdown+html", "# **Bold** <img src=x onerror=alert(1)> [link](http://example.invalid) `code` $E=mc^2$", "20_md_topic")
    one(p, "slashes/dots", "../../etc: a/b\\c?*|\"<>.")
    one(p, "multiline", "line one\nline two\nline three")
    one(p, "huge 200k", "A"*200_000, "21_huge")
    print("history bytes:", HIST.stat().st_size)
    one(p, "one char", "x")
    print("== double Enter / rapid submits")
    reset_fake(); newchat(p); script([{"sleep": 3}])
    box.fill("rapid topic"); box.press("Enter"); box.press("Enter")
    try:
        box.fill("second topic", timeout=1500); box.press("Enter", timeout=1500)
    except Exception as e: print("   second submit blocked:", type(e).__name__)
    time.sleep(8); idle(p)
    sup = sum(1 for e in chat_calls() if "supervisor of a multi-agent" in e["body"]["messages"][0]["content"])
    print("   pipelines:", sup, "| history:", [h["topic"][:30] for h in history()[-2:]])
    print("== double-click suggestion")
    reset_fake(); newchat(p); n=len(history())
    p.get_by_role("button", name="RAG vs fine-tuning in 2026").dblclick(); time.sleep(6); idle(p)
    sup = sum(1 for e in chat_calls() if "supervisor of a multi-agent" in e["body"]["messages"][0]["content"])
    print("   pipelines:", sup, "| new history entries:", len(history())-n)
print("errors:", errs[:10])
