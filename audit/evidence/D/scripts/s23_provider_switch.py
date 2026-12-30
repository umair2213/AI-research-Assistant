from common import *
def pick(p, name):
    p.locator('[data-testid="stSelectbox"]').click(); p.get_by_role("option", name=name).click(); time.sleep(.8); idle(p)
def setv(p, label, v):
    f=p.get_by_label(label, exact=True); f.fill(v); f.press("Enter"); time.sleep(.6); idle(p)
with browser() as c:
    p = open_app(c)
    setv(p, "Model ID", "my/custom-model"); setv(p, "API key", "sk-test-typed-000000000000")
    pick(p, "OpenAI"); pick(p, "OpenRouter")
    print("model after switching away and back:", p.get_by_label("Model ID").input_value(), "| key kept:", bool(p.get_by_label("API key", exact=True).input_value()))
