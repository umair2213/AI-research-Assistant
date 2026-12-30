from h import *
with browser() as c:
    p = open_app(c)
    print(p.evaluate("""() => [...new Set([...document.querySelectorAll('[data-testid]')].map(e=>e.dataset.testid))]"""))
    print("suggest selector matches:", p.evaluate("""() => document.querySelectorAll('[data-testid="stElementContainer"]:has(.ara-suggest) + [data-testid="stHorizontalBlock"] .stButton > button').length"""))
    print(p.evaluate("""() => { const e=document.querySelector('.ara-suggest').closest('[data-testid="stElementContainer"]'); const n=e.nextElementSibling; return n && (n.outerHTML.slice(0,300)) }"""))
    print("card selector matches:", p.evaluate("""() => document.querySelectorAll('[data-testid="stVerticalBlockBorderWrapper"]').length"""))
