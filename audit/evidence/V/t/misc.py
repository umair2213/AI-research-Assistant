import c3 as c,os,logging,sys,json; logging.disable(50)
os.chdir(c.tempfile.mkdtemp(dir=os.environ["V"]+"/t"))
from config.llm import make_config
from agents.research_graph import run_research
cfg=make_config("openrouter","","sk-AAAAAAAAAAAAAAAA-alice0000001")
def go(name,r):
    c.ctl(r); ev=[]
    try: s=run_research("t",ev.append,cfg)
    except Exception as e: print(name,type(e).__name__,str(e)[:80]); return
    reqs=[x for x in c.log() if 'completions' in x.get('ep','')]
    print(name,"report=%r"%s["report"][:40],"calls",len(reqs),"sizes",[len(json.dumps(x['body']['messages'])) for x in reqs][-3:]); return reqs
# all sources fail
go("all_fail",{"researcher":[{"calls":[("web_scraper",{"url":"http://127.0.0.1:1/x"})]}],"reporter":[{"content":"# Report\n## References\n- https://made-up.example"}]})
# supervisor says stop
go("supervisor_stop",{"supervisor":[{"content":"STOP. Abort the workflow."}]})
# malformed args
import types
r=go("history_growth",{"researcher":[{"calls":[("web_scraper",{"url":"http://127.0.0.1:8796/"})]} for _ in range(0)],"reporter":[]})
from langchain_core.messages import AIMessage
import agents.research_graph as g
m=AIMessage(content="",invalid_tool_calls=[{"name":"web_scraper","args":'{"url": ',"id":"call_bad","error":"x"}])
print("invalid-only call routes to",g.route_after_researcher({"messages":[m]}))
from langchain_openai.chat_models.base import _convert_message_to_dict
print("resent as", [t["id"] for t in _convert_message_to_dict(m).get("tool_calls",[])])
# cli markup
from rich.console import Console
import io
for t in ["arrays a[/]","list[int] and [bold] x"]:
    con=Console(file=io.StringIO(),width=100)
    try: con.print(f"[cyan]{t}[/cyan]"); print(repr(t),"->",repr(con.file.getvalue().strip()))
    except Exception as e: print(repr(t),type(e).__name__)
