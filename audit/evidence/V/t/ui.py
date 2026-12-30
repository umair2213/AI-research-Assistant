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
    # 1 cross-session events + 2 lost history
    ctl({"supervisor":[{"sleep":5,"content":"THOUGHT-OF-ALICE"},{"sleep":1,"content":"THOUGHT-OF-BOB"}]})
    a,b=tab(),tab(); send(a,"ALICE-SECRET-TOPIC"); time.sleep(2); send(b,"BOB-TOPIC"); done(a); done(b); time.sleep(2)
    for n,pg in (("A",a),("B",b)):
        pg.get_by_text("Agent activity log").click(); time.sleep(1); t=pg.locator(".ara-log").last.inner_text()
        print(n,"log lines",len(t.splitlines()),"ALICE-thought",("THOUGHT-OF-ALICE" in t),"BOB-thought","THOUGHT-OF-BOB" in t)
    print("history after concurrent A+B:",hist())
    # 3 sequential stale tabs + delete resurrection
    ctl(); os.remove(H) if os.path.exists(H) else None
    a,b=tab(),tab(); send(a,"first-A"); done(a); send(b,"second-B"); done(b); print("sequential:",hist())
    a.get_by_role("button",name="Delete all chats").click(); time.sleep(2); print("after A delete:",hist())
    b.get_by_text("Edit manually").click(); ed=b.get_by_label("Report Markdown"); ed.fill("# edited by B"); time.sleep(0.3)
    btn=b.get_by_role("button",name="Save my edits")
    btn.click(force=True); time.sleep(2.5); print("click1 saved:","# edited by B" in open(H).read(), "btn enabled now:",btn.is_enabled())
    btn.click(force=True) if btn.is_enabled() else None; time.sleep(2.5); print("click2 -> history:",hist())
    # 4 click during edit
    ctl({"editor":[{"sleep":6,"content":"<summary>s</summary><report># NEW-EDIT</report>"}]})
    send(b,"shorten it"); time.sleep(2); b.get_by_role("button",name="Download report (.md)").click(); time.sleep(9)
    print("edit after download click: applied",b.get_by_text("NEW-EDIT").count()>0,"instruction in thread",b.get_by_text("shorten it").count(),"llm calls",sum(x.get("role")=="editor" for x in log()))
    # 5 stop
    ctl({"supervisor":[{"sleep":8}]}); c=tab(); send(c,"stop-me"); time.sleep(2)
    c.get_by_role("button",name="Stop").click(); time.sleep(20)
    print("after Stop: Researching",c.get_by_text("Researching:").count(),"input disabled",c.get_by_test_id("stChatInputTextArea").is_disabled(),"saved",("stop-me" in hist()),"llm",len([x for x in log() if 'completions' in x['ep']]))
    c.screenshot(path=V+"/t/stop.png")
    # 6 refresh mid run
    ctl({"supervisor":[{"sleep":5}]}); d=tab(); send(d,"refresh-me"); time.sleep(2); d.reload(); time.sleep(12); print("after reload saved:","refresh-me" in hist(),"llm",len([x for x in log() if 'completions' in x['ep']]))
    br.close()
