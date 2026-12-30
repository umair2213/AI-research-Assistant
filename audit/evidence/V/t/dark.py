import time,os
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_context(color_scheme="dark",viewport={"width":1300,"height":900}).new_page(); pg.goto("http://127.0.0.1:8691"); pg.get_by_test_id("stChatInputTextArea").wait_for(); time.sleep(1)
    pg.get_by_role("button",name="old chat").click(); time.sleep(3); pg.screenshot(path=os.environ["V"]+"/t/dark.png"); b.close()
