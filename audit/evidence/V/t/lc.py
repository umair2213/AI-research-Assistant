import time,json,urllib.request,os
from playwright.sync_api import sync_playwright
urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8791/ctl",json.dumps({"rules":{"reporter":[{"content":[{"type":"text","text":"# A"},{"type":"text","text":"B"}]}]}}).encode()))
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(); pg.goto("http://127.0.0.1:8691"); ta=pg.get_by_test_id("stChatInputTextArea"); ta.wait_for(); ta.fill("lc"); ta.press("Enter"); time.sleep(8)
    print("exception boxes",pg.get_by_test_id("stException").count(), pg.get_by_test_id("stException").first.inner_text()[:90] if pg.get_by_test_id("stException").count() else "")
    h=json.load(open(os.environ["V"]+"/app/sessions/history.json")); print("persisted report type",type(h[-1]["report"]).__name__); b.close()
