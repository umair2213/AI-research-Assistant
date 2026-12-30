import c3 as c,logging,os,sys,threading,time; logging.disable(50)
os.chdir(c.tempfile.mkdtemp(dir=os.environ["V"]+"/t"))
from config.llm import make_config
from agents.research_graph import run_research
cfg=make_config("openrouter","","sk-AAAAAAAAAAAAAAAA-alice0000001")
mode=sys.argv[1]; res={}
def go(i):
    try: run_research("t%d"%i,llm_config=cfg); res[i]="ok"
    except Exception as e: res[i]=type(e).__name__
if mode=="two":
    ts=[threading.Thread(target=go,args=(i,)) for i in range(2)]
    for i,t in enumerate(ts):
        t.start(); time.sleep(float(sys.argv[2]))
    [t.join() for t in ts]
else:
    # one run; reporter issues two rag_retriever calls after rag_builder ran
    r={"reporter":[{"calls":[("rag_retriever",{"query":"a"}),("rag_retriever",{"query":"b"})]}]}
    if mode=="researcher_first": r={"researcher":[{"calls":[("rag_retriever",{"query":"a"}),("rag_retriever",{"query":"b"})]}]}
    c.ctl(r); go(0)
print(mode,sys.argv[2:],res)
