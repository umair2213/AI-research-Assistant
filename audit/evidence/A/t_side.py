import json, urllib.request, time
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(); pg.goto("http://127.0.0.1:8631/"); pg.wait_for_selector("text=hi", timeout=30000); time.sleep(2); b.close()
print("fresh visitor's browser hit attacker URL from another session's saved-chat label:", any(h["path"]=="/px_sidebar" for h in json.load(urllib.request.urlopen("http://127.0.0.1:8632/_hits"))))
