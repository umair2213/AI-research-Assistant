import c3 as c,logging,os; logging.disable(50)
os.chdir(c.tempfile.mkdtemp(dir=os.environ["V"]+"/t"))
import requests,wikipedia
from config.llm import make_config
from agents.research_graph import run_research
cfg=make_config("openrouter","","sk-AAAAAAAAAAAAAAAA-alice0000001")
print("wiki API_URL",wikipedia.wikipedia.API_URL)
def boom(*a,**k): raise requests.exceptions.ConnectionError("down")
wikipedia.wikipedia.requests.get=boom
c.ctl({"researcher":[{"calls":[("wikipedia",{"query":"solar"})]}]})
try: run_research("s",llm_config=cfg); print("wiki down: ok")
except Exception as e: print("wiki down: ABORT",type(e).__name__)
