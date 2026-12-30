from h import *
errs = []
reset_fake(); clear_history()
with browser() as c:
    p = open_app(c, errs)
    shot(p, "01_empty")
    chat(p, "Vector databases")
    shot(p, "02_report")
    print(text(p)[:1500])
    print("--- sidebar:", text(p, '[data-testid="stSidebar"]'))
    print("chat calls:", len(chat_calls()), "history:", len(history()))
print("errors:", errs[:10])
