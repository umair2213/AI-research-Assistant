import os; os.environ["ANTHROPIC_BASE_URL"]="http://127.0.0.1:8793"
import c3 as c,logging,time; logging.disable(50)
from config.llm import LLMConfig,make_config
import rag.retriever as R
class E:
    def embed_documents(s,t): return [[1.0]*8 for _ in t]
    def embed_query(s,t): return [1.0]*8
R.build_embeddings=lambda cfg=None:E()
from agents.research_graph import run_research
for model,blocks in [("",None),("claude-sonnet-4-5",[{"type":"text","text":"# A part"},{"type":"text","text":"B part"}]),("claude-sonnet-4-5",None),("claude-sonnet-4-5",[{"type":"thinking","thinking":"","signature":"s"},{"type":"text","text":"# Report"}])]:
    c.ctl({"reporter":[{"blocks":blocks}] if blocks else []}); t=time.time()
    cfg=make_config("anthropic",model,"sk-ant-FAKEFAKEFAKE-000000001")
    try: r=run_research("t",llm_config=cfg)["report"]; print(cfg.model,"report=",repr(r)[:60])
    except Exception as e: print(cfg.model,type(e).__name__,str(e)[:90],"secs %.1f http=%d"%(time.time()-t,len(c.log())))
