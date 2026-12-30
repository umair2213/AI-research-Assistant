from common import *
with browser() as c:
    seed(); p = open_app(c); open_chat(p)
    p.get_by_text("Edit manually").click(); time.sleep(1)
    ta = p.get_by_role("textbox", name="Report Markdown")
    for attempt in (1, 2, 3):
        ta.click(); p.keyboard.press("Control+End"); p.keyboard.type(f"\nTYPED-{attempt}")
        for click_no in (1, 2):
            bb = p.get_by_role("button", name="Save my edits").bounding_box()
            p.mouse.click(bb["x"]+bb["width"]/2, bb["y"]+bb["height"]/2); time.sleep(2); idle(p)
            saved = f"TYPED-{attempt}" in history()[0]["report"]
            print(f"attempt {attempt} click {click_no}: saved={saved}")
            if saved: break
    print("== dollar amounts in a report")
    d = history(); d[0]["report"] = "A: Pricing is $5-$10 per month.\n\nB: Revenue grew from $3M to $5M.\n\nC: It costs $20/user (was $25).\n\nD: US$5 vs US$10."
    HIST.write_text(json.dumps(d)); p.reload(); p.wait_for_selector('[data-testid="stChatInput"] textarea'); idle(p); open_chat(p)
    print("katex nodes:", p.locator(".katex").count()); print(report_box(p).split("Research time")[1].replace("\n","⏎")[:300])
    shot(p, "22b_dollar")
