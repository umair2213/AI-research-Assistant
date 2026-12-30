import json,time,urllib.request,os
from playwright.sync_api import sync_playwright
V=os.environ["V"]; H=V+"/app/sessions/history.json"
def ctl(r=None): urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8791/ctl",json.dumps({"rules":r or {}}).encode()))
def log(): return json.load(urllib.request.urlopen("http://127.0.0.1:8791/log"))
hist=lambda:[h["topic"] for h in json.load(open(H))] if os.path.exists(H) else []
with sync_playwright() as p:
    br=p.chromium.launch()
    def tab():
        pg=br.new_context(viewport={"width":1400,"height":900}).new_page(); pg.goto("http://127.0.0.1:8691"); pg.get_by_test_id("stChatInputTextArea").wait_for(); time.sleep(1); return pg
    def send(pg,t): ta=pg.get_by_test_id("stChatInputTextArea"); ta.fill(t); ta.press("Enter")
    def done(pg): pg.get_by_text("Research report",exact=True).wait_for(timeout=60000); time.sleep(1)
    ctl({"supervisor":[{"sleep":5,"content":"THOUGHT-OF-ALICE"},{"content":"THOUGHT-OF-BOB"}],"researcher":[{"sleep":10,"content":"bob research"}]})
    a,b=tab(),tab(); send(a,"ALICE-SECRET-TOPIC"); time.sleep(2); send(b,"BOB-TOPIC"); done(a); done(b); time.sleep(1)
    for n,pg in (("A",a),("B",b)):
        pg.get_by_text("Agent activity log").click(); time.sleep(1); t=pg.locator(".ara-log").last.inner_text()
        print(n,"log lines",len(t.splitlines()),"ALICE-thought",("THOUGHT-OF-ALICE" in t),"BOB-thought","THOUGHT-OF-BOB" in t)
    br.close()
