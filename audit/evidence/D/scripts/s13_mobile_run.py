from common import *
with sync_playwright() as pw:
    b = pw.chromium.launch(); reset_fake(); clear_history()
    c = b.new_context(viewport={"width":320,"height":640}, is_mobile=True, has_touch=True); p = c.new_page(); p.goto(URL)
    p.wait_for_selector('[data-testid="stChatInput"] textarea'); idle(p)
    p.locator('[data-testid="stSidebarCollapseButton"] button').click(force=True); time.sleep(1.2)
    p.screenshot(path=str(SHOTS / "26_320_empty.png"))
    script([{"sleep": 4}]); chat(p, "mobile run topic", wait=False); time.sleep(2.5)
    p.screenshot(path=str(SHOTS / "27_320_running.png"))
    time.sleep(6); idle(p)
    p.locator(".ara-stats").scroll_into_view_if_needed(); time.sleep(1)
    p.screenshot(path=str(SHOTS / "28_320_stats.png"))
    print("sidebar box after run:", p.locator('[data-testid="stSidebar"]').bounding_box())
    b.close()
