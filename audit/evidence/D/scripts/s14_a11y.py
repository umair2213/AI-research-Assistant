from common import *
JS = r"""() => {
 const parse=c=>{const m=c.match(/[\d.]+/g); if(!m) return null; return {r:+m[0],g:+m[1],b:+m[2],a:m[3]===undefined?1:+m[3]}};
 const over=(f,b)=>({r:f.r*f.a+b.r*(1-f.a),g:f.g*f.a+b.g*(1-f.a),b:f.b*f.a+b.b*(1-f.a),a:1});
 const lum=c=>{const f=v=>{v/=255;return v<=.03928?v/12.92:((v+.055)/1.055)**2.4};return .2126*f(c.r)+.7152*f(c.g)+.0722*f(c.b)};
 const bgOf=e=>{const stack=[];for(let n=e;n;n=n.parentElement){const s=getComputedStyle(n);const c=parse(s.backgroundColor);
    if(s.backgroundImage.includes('gradient')){const g=parse(s.backgroundImage.match(/rgba?\([^)]*\)/)[0]);stack.push(g);if(g.a==1)break;}
    if(c&&c.a>0){stack.push(c); if(c.a==1)break;}}
   let base={r:228,g:232,b:245,a:1}; for(let i=stack.length-1;i>=0;i--) base=over(stack[i],base); return base};
 const out=new Map();
 for(const e of document.querySelectorAll('body *')){
   const own=[...e.childNodes].filter(n=>n.nodeType===3&&n.textContent.trim()).map(n=>n.textContent.trim()).join(' ');
   const ph = (e.tagName==='TEXTAREA'||e.tagName==='INPUT') && e.placeholder;
   if(!own) continue; const r=e.getBoundingClientRect(); if(!r.width||!r.height) continue; const s=getComputedStyle(e);
   if(s.visibility==='hidden'||e.closest('[data-testid="stIconMaterial"]')) continue;
   let op=1; for(let n=e;n;n=n.parentElement) op*=+getComputedStyle(n).opacity;
   const bg=bgOf(e); const fg=parse(s.color); fg.a*=op; const f=over(fg,bg);
   const L1=lum(f),L2=lum(bg); const cr=(Math.max(L1,L2)+.05)/(Math.min(L1,L2)+.05);
   const size=parseFloat(s.fontSize), bold=+s.fontWeight>=700; const need=(size>=24||(size>=18.66&&bold))?3:4.5;
   const dis=!!e.closest('button:disabled');
   if(cr<need && !dis) out.set(own.slice(0,40), {cr:+cr.toFixed(2), need, px:+size.toFixed(1)});
 }
 return [...out.entries()].sort((a,b)=>a[1].cr-b[1].cr) }"""
with browser() as c:
    reset_fake(); clear_history(); p = open_app(c); time.sleep(1.5)
    print("== contrast failures, empty state"); [print("  ", k, v) for k, v in p.evaluate(JS)]
    seed(); p.reload(); p.wait_for_selector('[data-testid="stChatInput"] textarea'); idle(p); open_chat(p); time.sleep(2)
    print("== contrast failures, report state"); [print("  ", k, v) for k, v in p.evaluate(JS)]
    print("== page semantics")
    print(p.evaluate("""() => ({lang: document.documentElement.lang, title: document.title,
      headings: [...document.querySelectorAll('h1,h2,h3')].map(h=>h.tagName+':'+h.innerText.slice(0,30)),
      landmarks: [...document.querySelectorAll('main,nav,aside,header,[role=main],[role=navigation],[role=complementary]')].map(e=>e.tagName+(e.getAttribute('role')?'['+e.getAttribute('role')+']':'')),
      liveRegions: document.querySelectorAll('[aria-live],[role=status],[role=alert],[role=log]').length,
      unnamedButtons: [...document.querySelectorAll('button')].filter(b=>b.offsetParent&&!(b.innerText.trim()||b.getAttribute('aria-label')||b.title)).length,
      chatLabel: document.querySelector('[data-testid="stChatInput"] textarea').getAttribute('aria-label'),
      activeChatMarked: !!document.querySelector('[data-testid="stSidebar"] [aria-current], [data-testid="stSidebar"] [aria-selected="true"]') })"""))
    print("== keyboard tab order (report state)")
    p.reload(); p.wait_for_selector('[data-testid="stChatInput"] textarea'); idle(p); open_chat(p); idle(p)
    p.evaluate("document.activeElement && document.activeElement.blur()"); p.mouse.click(5, 450)
    seen=[]
    for i in range(30):
        p.keyboard.press("Tab"); time.sleep(.15)
        info = p.evaluate("""() => { const e=document.activeElement; const s=getComputedStyle(e);
           let ring = (s.outlineStyle!=='none' && parseFloat(s.outlineWidth)>0 ? 'outline' : '') + (s.boxShadow!=='none' ? '+shadow' : '');
           return [e.tagName, (e.getAttribute('aria-label')||e.innerText||e.placeholder||'').replace(/\\n/g,' ').slice(0,28), ring] }""")
        seen.append(info); print("  ", i+1, info)
    print("== keyboard only: activate 'New chat' in sidebar and submit a topic")
    p.locator(".st-key-new_chat button").focus(); p.keyboard.press("Enter"); time.sleep(.8); idle(p)
    print("   new chat via Enter:", p.get_by_role("button", name="Download report (.md)").count()==0)
    p.locator('[data-testid="stChatInput"] textarea').focus(); p.keyboard.type("kb topic"); p.keyboard.press("Enter"); time.sleep(.8); idle(p)
    print("   report via keyboard:", p.get_by_role("button", name="Download report (.md)").count()==1, "| focus after run:", p.evaluate("document.activeElement.tagName"))
    p.get_by_role("button", name="Download report (.md)").focus(); p.screenshot(path=str(SHOTS/"30_focus_download.png"))
    p.keyboard.press("Tab"); p.keyboard.press("Tab"); time.sleep(.3); p.screenshot(path=str(SHOTS/"31_focus_expander.png"))
