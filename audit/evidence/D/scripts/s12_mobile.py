from common import *
WIDE = BASE + "\n\n| c1 | c2 | c3 | c4 | c5 | c6 |\n|---|---|---|---|---|---|\n|" + "|".join(["longvalue-number"]*6) + "|\n\nhttps://example.invalid/" + "p"*150
with sync_playwright() as pw:
    b = pw.chromium.launch()
    for name, vp, extra in [("iphone", {"width":390,"height":844}, dict(is_mobile=True, has_touch=True, device_scale_factor=1)),
                            ("tiny", {"width":320,"height":568}, dict(is_mobile=True, has_touch=True, device_scale_factor=1)),
                            ("tablet", {"width":768,"height":1024}, {})]:
        seed(); d = history(); d[0]["report"] = WIDE; HIST.write_text(json.dumps(d))
        c = b.new_context(viewport=vp, **extra); p = c.new_page(); p.goto(URL)
        p.wait_for_selector('[data-testid="stChatInput"] textarea'); idle(p)
        side = p.locator('[data-testid="stSidebar"]')
        def sidew(): 
            bb = side.bounding_box(); return (round(bb["x"]), round(bb["width"])) if bb else None
        print(f"== {name} {vp['width']}: sidebar (x,width) on load={sidew()}")
        p.screenshot(path=str(SHOTS / f"23_{name}_first_load.png"))
        def covered():
            return p.evaluate("""() => { const t=document.querySelector('[data-testid="stChatInput"] textarea').getBoundingClientRect();
               const e=document.elementFromPoint(t.x+t.width/2, t.y+t.height/2); return !document.querySelector('[data-testid="stChatInput"]').contains(e) }""")
        print("   chat input covered on load:", covered())
        open_chat(p); time.sleep(1)
        print("   after picking a saved chat: sidebar", sidew(), "| chat input covered:", covered())
        p.screenshot(path=str(SHOTS / f"24_{name}_after_pick.png"))
        if sidew() and sidew()[0] >= 0:
            p.locator('[data-testid="stSidebarCollapseButton"] button').click(force=True); time.sleep(1.2)
        print("   after collapse: sidebar", sidew(), "| expand button box:", p.locator('[data-testid="stExpandSidebarButton"]').first.bounding_box())
        p.screenshot(path=str(SHOTS / f"25_{name}_report.png"))
        print("   horizontal overflow px:", p.evaluate("""() => { const m=[document.documentElement, ...document.querySelectorAll('[data-testid="stMain"], section, [data-testid="stAppScrollToBottomContainer"], [data-testid="stMainBlockContainer"]')]; return Math.max(...m.map(e=>e.scrollWidth-e.clientWidth)) }"""))
        print("   small touch targets (<44px high):", p.evaluate("""() => [...document.querySelectorAll('button')].filter(b=>b.offsetParent && b.getBoundingClientRect().height<44).map(b=>(b.innerText||b.getAttribute('aria-label')||'?').slice(0,20)+':'+Math.round(b.getBoundingClientRect().height)).slice(0,12)"""))
        c.close()
    b.close()
