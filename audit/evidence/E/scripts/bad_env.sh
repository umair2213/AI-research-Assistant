#!/bin/bash
# One run_research per bad setting: where does it fail, and how many paid LLM calls happen first?
S=/tmp/claude-1000/s/196745769850/scratchpad; D=$S/agents/E
source $S/harness/env.sh; export LOG_LEVEL=CRITICAL
cd $D/app; rm -rf chroma_db
cat > $D/scripts/one_run.py <<'PY'
import sys
from common import *
try:
    import patch_llm  # noqa
    import agents.research_graph as rg
except Exception as exc:
    print(f"  STARTUP crash: {type(exc).__name__}: {str(exc)[:110]}"); sys.exit(0)
reset()
mode(reporter_tools=True, researcher_tools=[{"name": "web_scraper", "args": {"url": FAKE + "/page?kb=4&tag=E"}}])
try:
    f = rg.run_research("env-test"); r = "run OK report_chars=%d" % len(f["report"])
    tool = [str(m.content)[:100] for m in f["messages"] if getattr(m, "name", "") == "rag_retriever"]
    if tool and "Error" in tool[0]:
        r += " | rag_retriever returned: " + tool[0].replace("\n", " ")
except Exception as exc:
    r = f"RUN failed: {type(exc).__name__}: {str(exc)[:110]}"
n = sum(1 for x in reqlog() if x["kind"] == "chat")
print(f"  {r}  [LLM calls made: {n}]")
PY
touch $D/notadir
for setting in "MAX_SEARCH_RESULTS=" "MAX_RAG_CHUNKS=" "MAX_RAG_CHUNKS=eight" "MAX_RAG_CHUNKS=0" "MAX_RAG_CHUNKS=-1" "MAX_SEARCH_RESULTS=-5" \
   "CHROMA_PERSIST_DIR=$D/notadir/db" "CHROMA_PERSIST_DIR=/proc/nope" "LLM_PROVIDER=openrouterr" "LOG_LEVEL=verbose" \
   "LLM_MODEL=no/such-model" "OPENROUTER_API_KEY=" "OPENROUTER_API_KEY=your_openrouter_api_key_here"; do
  echo "$setting" | sed "s#$S#\$S#"
  env "$setting" $VENV/bin/python $D/scripts/one_run.py 2>/dev/null
done
