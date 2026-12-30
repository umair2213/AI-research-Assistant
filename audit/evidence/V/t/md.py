import time,json,urllib.request
from playwright.sync_api import sync_playwright
urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8792/ctl",b"{}"))
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(); pg.goto("http://127.0.0.1:8691"); pg.get_by_test_id("stChatInputTextArea").wait_for(); time.sleep(3)
    print("on load:",[x.get("get") for x in json.load(urllib.request.urlopen("http://127.0.0.1:8792/log")) if "get" in x])
    pg.locator(".st-key-hist_0 button").click(); time.sleep(4)
    pg.get_by_text("Agent activity log").click(); time.sleep(2)
    print("after open:",sorted({x.get("get") for x in json.load(urllib.request.urlopen("http://127.0.0.1:8792/log")) if "get" in x}),"script ran",pg.evaluate("window.x||null"))
    b.close()
