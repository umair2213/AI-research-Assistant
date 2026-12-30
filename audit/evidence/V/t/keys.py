import c,collections
from config.llm import make_config
from agents.research_graph import run_research
def go(k,topic="solar"):
    c.ctl(bad=BAD)
    try: run_research(topic,llm_config=make_config("openrouter","",k)); r="ok"
    except Exception as e: r=type(e).__name__
    print(k[-12:],r,dict(collections.Counter((x["ep"].split('/')[-1],x["auth"]) for x in c.log())))
BAD=[]
go("sk-AAAAAAAAAAAAAAAA-alice0000001"); go("sk-BBBBBBBBBBBBBBBB-bob000000002")
BAD=["alice0000001"]; go("sk-BBBBBBBBBBBBBBBB-bob000000002")
