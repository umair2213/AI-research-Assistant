import c3 as c,logging,os,sys,collections; logging.disable(50)
os.chdir(c.tempfile.mkdtemp(dir=os.environ["V"]+"/t"))
from config.llm import make_config,use_config
from agents.research_graph import run_research
import rag.retriever as R
a=make_config("openrouter","","sk-AAAAAAAAAAAAAAAA-alice0000001"); b=make_config("openrouter","","sk-BBBBBBBBBBBBBBBB-bob000000002")
page="ALICE-PRIVATE-NOTE "+"solar panel efficiency details. "*12
c.ctl({"researcher":[{"content":page}]}); run_research("solar",llm_config=a)
c.ctl({"reporter":[{"calls":[("rag_retriever",{"query":"medieval history"})]}]}); run_research("medieval history",llm_config=b)
tm=[x["content"] for r in c.log() if r.get("role")=="reporter" for x in r["body"]["messages"] if x["role"]=="tool"]
print("bob sees alice:", any("ALICE-PRIVATE" in t for t in tm), "| source headers:",sorted({l for t in tm for l in t.splitlines() if l.startswith("[Chunk")})[:3])
for i in range(1,11):
    c.ctl({"researcher":[{"content":"\n\n".join(f"para{j} "+("solar fact %d. "%j)*60 for j in range(8))}]}); run_research("solar",llm_config=a)
    with use_config(a): d=R.get_vector_store().similarity_search("para0 solar",k=8)
    if i in(1,2,5,10): print("run",i,"distinct in top8:",len({x.page_content for x in d}))
g=None
with use_config(a): g=R.get_vector_store().get()
print("count",len(g["ids"]),collections.Counter((m or {}).get("source") for m in g["metadatas"]))
