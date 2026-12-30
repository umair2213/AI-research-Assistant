from common import *
with browser() as c:
    seed(); p = open_app(c)
    print("baseweb input nodes:", p.locator('div[data-baseweb="input"]').count(), "| baseweb select:", p.locator('div[data-baseweb="select"]').count(), "| base-input:", p.locator('div[data-baseweb="base-input"]').count())
    print("unnamed buttons:", p.evaluate("""() => [...document.querySelectorAll('button')].filter(b=>b.offsetParent&&!(b.innerText.trim()||b.getAttribute('aria-label')||b.title)).map(b=>b.outerHTML.slice(0,200))"""))
    p.locator('[data-testid="stSidebarCollapseButton"] button').focus(); 
    p.keyboard.press("Tab"); time.sleep(.5); p.screenshot(path=str(SHOTS/"32a.png"), clip={"x":0,"y":180,"width":300,"height":260})
    p.keyboard.press("Tab"); time.sleep(.5); p.screenshot(path=str(SHOTS/"32b.png"), clip={"x":0,"y":180,"width":300,"height":260})
    print("sidebar collapse button visible without hover:", p.locator('[data-testid="stSidebarCollapseButton"] button').is_visible())
