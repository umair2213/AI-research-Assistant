from common import *
with browser() as c:
    reset_fake(); clear_history(); p = open_app(c); script([{},{},{"content": ""}]); chat(p, "vanishing topic")
    print("listed before reload:", p.get_by_role("button", name="vanishing topic").count())
    p.reload(); p.wait_for_selector('[data-testid="stChatInput"] textarea'); idle(p)
    print("listed after reload:", p.get_by_role("button", name="vanishing topic").count())
