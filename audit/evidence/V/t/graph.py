import c3 as c,os,logging; logging.disable(50)
os.chdir(c.tempfile.mkdtemp(dir=os.environ["V"]+"/t"))
from config.llm import make_config
from agents.research_graph import run_research
cfg=make_config("openrouter","","sk-AAAAAAAAAAAAAAAA-alice0000001")
def go(name,rules,topic="solar power"):
    c.ctl(rules); ev=[]
    try:
        s=run_research(topic,ev.append,cfg); r=s["report"]
        print(name,"-> OK report=%r"%r[:90],"len",len(r),"last",ev[-1]["type"])
    except BaseException as e: print(name,"-> ABORT",type(e).__name__,str(e)[:110],"llm_calls",sum('completions' in x.get('ep','') for x in c.log()))
save=lambda t,body="# FULL REPORT BODY":{"calls":[("save_report",{"content":body,"topic":t})]}
go("slash",{"reporter":[save("CI/CD pipelines")]},"CI/CD pipelines")
go("slash_after_report",{"reporter":[{**save("TCP/IP"),"content":"# FINAL TEXT written"}]})
go("save_then_confirm",{"reporter":[save("x"),{"content":"The report has been saved."}]})
go("empty",{"reporter":[{"content":""}]})
go("length",{"reporter":[{"content":"# Report\n\nSolar panels conv","finish":"length"}]})
go("list_content(openai-compat)",{"reporter":[{"content":[{"type":"text","text":"# A"},{"type":"text","text":"B"}]}]})
go("embed500",{"embed":{"status":500},"reporter":[]} if False else {"embed":{"status":500}},"z "*5)
go("big_supervisor_embed500",{"embed":{"status":500}})
go("summarizer400",{"researcher":[{"calls":[("text_summarizer",{"text":"abc"})]}],"other":[{"status":400,"loop":True}]})
go("loop_researcher",{"researcher":[{"calls":[("rag_retriever",{"query":"q"})],"loop":True}]})
go("R19Q4",{"researcher":[{"calls":[("rag_retriever",{"query":"q"})]} for _ in range(19)],"reporter":[{"calls":[("rag_retriever",{"query":"q"})]} for _ in range(4)]+[{"content":"# FINAL"}]})
print("reporter_requested_final",sum(x.get("role")=="reporter" for x in c.log()))
# traversal
go("traversal",{"reporter":[save("../../vesc")]})
import glob; print(os.getcwd(), glob.glob("../vesc*")+glob.glob("../../vesc*"))
# injection: hidden text reaches model; model-chosen URL fetched unchecked (redirect followed)
go("ssrf_agent",{"researcher":[{"calls":[("web_scraper",{"url":"http://127.0.0.1:8792/redir"})]}]})
m=[str(x.get("content")) for r in c.log() if r.get("role")=="researcher" for x in r["body"]["messages"] if x["role"]=="tool"]
print("tool msg:",m[:1])
# source tags
from rag.retriever import get_vector_store
import collections
print("sources",collections.Counter(md.get("source") for md in get_vector_store().get()["metadatas"]))
