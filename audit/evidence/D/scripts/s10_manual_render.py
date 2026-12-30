from common import *
OTHER = {"topic": "Other topic", "report": "# Other report", "log": [], "ts": "Jan 02 · 10:00", "chat": [], "versions": []}
DOLLAR = "# Prices\n\nThe plan rose from $5 to $10 per seat, and the pro tier is $20.\n\n| a | b | c | d | e | f | g | h |\n|---|---|---|---|---|---|---|---|\n|" + "|".join(["longvalue-number"]*8) + "|\n\n```\n" + "x = 1  # " + "verylong "*30 + "\n```\n\nhttps://example.invalid/" + "p"*200
def manual(p):
    if not p.get_by_role("textbox", name="Report Markdown").is_visible():
        p.get_by_text("Edit manually").click(); time.sleep(1)
    return p.get_by_role("textbox", name="Report Markdown")
with browser() as c:
    seed([OTHER]); p = open_app(c); open_chat(p)
    print("== type then click Save directly with the mouse")
    ta = manual(p); ta.click(); p.keyboard.press("Control+End"); p.keyboard.type("\nTYPED-LINE")
    bb = p.get_by_role("button", name="Save my edits").bounding_box()
    p.mouse.click(bb["x"]+bb["width"]/2, bb["y"]+bb["height"]/2); time.sleep(2); idle(p)
    print("   saved after ONE click:", "TYPED-LINE" in history()[1]["report"], "| editor still open:", p.get_by_role("textbox", name="Report Markdown").is_visible())
    print("== unsaved draft, then open another chat and come back")
    ta = manual(p); ta.fill("UNSAVED DRAFT WORK"); ta.blur(); time.sleep(1); idle(p)
    open_chat(p, "Other topic"); open_chat(p)
    print("   draft kept:", "UNSAVED" in manual(p).input_value())
    print("== unsaved draft, then chat edit")
    ta = manual(p); ta.fill("UNSAVED DRAFT 2"); ta.blur(); time.sleep(1); idle(p)
    script([edit_reply("# Edited by chat", "ok")]); chat(p, "change")
    print("   draft kept:", "UNSAVED" in manual(p).input_value(), "| any warning:", p.locator('[data-testid="stAlert"]').count())
    print("== clear the editor completely")
    ta = manual(p); ta.fill(""); ta.blur(); time.sleep(1); idle(p)
    print("   save disabled:", p.get_by_role("button", name="Save my edits").is_disabled(), "| explanation shown:", p.locator('[data-testid="stAlert"]').count())
    print("== undo depth cap")
    for i in range(23):
        ta = manual(p); ta.fill(f"v{i}"); ta.blur(); time.sleep(.3); idle(p, settle=.5); click(p, "Save my edits")
    print("   versions kept:", len(history()[1]["versions"]), "| oldest:", history()[1]["versions"][0][:20].replace("\n"," "))
    print("== dollar signs / wide content rendering")
    seed(); d = history(); d[0]["report"] = DOLLAR; HIST.write_text(json.dumps(d))
    p.reload(); p.wait_for_selector('[data-testid="stChatInput"] textarea'); idle(p); open_chat(p)
    print("   rendered:", report_box(p).split("Prices")[1][:200].replace("\n","⏎"))
    print("   katex nodes:", p.locator(".katex").count())
    shot(p, "22_dollar")
