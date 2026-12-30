import c3 as c,os,logging,json; logging.disable(50)
os.chdir(c.tempfile.mkdtemp(dir=os.environ["V"]+"/t"))
from config.llm import make_config
from agents.research_graph import run_research
c.ctl({"researcher":[{"calls":[("text_summarizer",{"text":"t"})]} for _ in range(8)],"other":[{"content":"s"*8000} for _ in range(8)]})
run_research("t",llm_config=make_config("openrouter","","sk-AAAAAAAAAAAAAAAA-alice0000001"))
s=[(x["role"],len(json.dumps(x["body"]["messages"]))) for x in c.log() if "completions" in x.get("ep","") and x["role"]!="other"]
print(s[1],s[-2:], "total",sum(n for _,n in s))
