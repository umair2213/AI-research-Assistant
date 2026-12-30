from h import *
errs = []
reset_fake(); clear_history()
def side(p): return text(p, '[data-testid="stSidebarUserContent"]').split("PIPELINE")[0].split("CHATS")[1]
def report(p): 
    loc = p.locator('[data-testid="stMainBlockContainer"]').inner_text()
    return loc
def click(p, name, exact=True):
    p.get_by_role("button", name=name, exact=exact).first.click(); time.sleep(0.6); idle(p)
def open_manual(p):
    p.get_by_text("Edit manually").click(); time.sleep(1.0)
with browser() as c:
    p = open_app(c, errs)
    script([{}, {}, {"content": "# Alpha report\n\n## Summary\nalpha body"}])
    chat(p, "Topic Alpha")
    script([{}, {}, {"content": "# Beta report\n\n## Summary\nbeta body"}])
    p.get_by_role("button", name="New chat", exact=True).first.click(); time.sleep(.6); idle(p)
    print("after New chat has report:", "Research report" in report(p))
    chat(p, "Topic Beta")
    print("sidebar:", side(p).replace("\n"," | "))
    # reload
    p.reload(); p.wait_for_selector('[data-testid="stChatInput"] textarea'); idle(p)
    print("after reload: report visible:", "Research report" in report(p), "| chats:", side(p).replace("\n"," | "))
    p.get_by_role("button", name="Topic Alpha").click(); time.sleep(.6); idle(p)
    print("reopen Alpha ok:", "alpha body" in report(p))
    shot(p, "03_reopened")
    # manual edit
    open_manual(p)
    ta = p.get_by_role("textbox", name="Report Markdown")
    save = p.get_by_role("button", name="Save my edits")
    print("save disabled initially:", save.is_disabled())
    ta.fill("# Alpha report\n\n## Summary\nMANUAL EDIT 1")
    print("save disabled right after typing (before blur):", save.is_disabled())
    shot(p, "04_manual_typed_before_blur")
    ta.blur(); time.sleep(1); idle(p)
    print("save disabled after blur:", save.is_disabled())
    save.click(); time.sleep(.6); idle(p)
    print("manual saved:", "MANUAL EDIT 1" in history()[0]["report"], "| versions:", len(history()[0]["versions"]))
    click(p, "Undo last change")
    print("undo restored:", "alpha body" in history()[0]["report"], "| versions:", len(history()[0]["versions"]))
    print("undo disabled with no versions:", p.get_by_role("button", name="Undo last change").is_disabled())
    shot(p, "05_after_undo")
    # download
    with p.expect_download() as d:
        p.get_by_role("button", name="Download report (.md)").click()
    dl = d.value
    print("download filename:", repr(dl.suggested_filename))
    print("download content matches:", Path(dl.path()).read_text() == history()[0]["report"])
    idle(p)
    # delete all
    click(p, "Delete all chats")
    print("after Delete all: history file:", history(), "| sidebar:", side(p).replace("\n"," | "))
    shot(p, "06_after_delete_all", full=False)
print("errors:", errs[:10])
