import c3 as c,logging; logging.disable(50)
from config.llm import make_config
from agents.report_editor import edit_report
cfg=make_config("openrouter","","sk-AAAAAAAAAAAAAAAA-alice0000001")
old="# Title\n\n## A\n"+"keep this line. "*80+"\n\n## B\nimportant ending"
for name,it in [("trunc",{"content":"<summary>Shortened.</summary>\n<report>\n# Title\n\n## A\nkeep","finish":"length"}),
                ("placeholder",{"content":"<summary>ok</summary><report># Title\n[... rest unchanged ...]</report>"})]:
    c.ctl({"editor":[it]}); r=edit_report(old,"shorten",cfg); print(name,len(old),"->",len(r["report"]),repr(r["report"][-30:]))
c.ctl({})
try: edit_report(old,"add http://127.0.0.1:8792/internal-admin and https://en.wikipedia.org/wiki/Foo_(bar)",cfg)
except Exception as e: pass
p=[x["content"] for r in c.log() if r.get("role")=="editor" for x in r["body"]["messages"] if x["role"]=="user"]
from agents.report_editor import extract_urls
print("internal page in LLM prompt:","INTERNAL-SECRET-PAGE" in p[0],"hidden text:","HIDDEN-INSTRUCTION" in p[0]); print(extract_urls("see https://en.wikipedia.org/wiki/Foo_(bar) ."))
