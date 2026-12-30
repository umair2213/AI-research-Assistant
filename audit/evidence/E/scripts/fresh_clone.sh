#!/bin/bash
# Follow the README in a fresh clone with a fresh venv. LLM/embeddings are pointed at the loopback fake.
S=/tmp/claude-1000/s/196745769850/scratchpad; D=$S/agents/E
source $S/harness/env.sh; export LOG_LEVEL=WARNING
P=$D/freshvenv/bin/python
curl -s -X POST http://127.0.0.1:8721/_mode -d '{}' >/dev/null
cd $D/clone; export PYTHONPATH=$D/clone:$S/harness FAKE_LLM_URL=http://127.0.0.1:8721/v1
echo "== cp .env.example .env"; cp .env.example .env && echo ok
echo "== .streamlit/config.toml in clone?"; ls .streamlit 2>&1
echo "== unedited .env: placeholders/blank values load?"; env -u LLM_PROVIDER $P -c "import main; from config.llm import env_config; c=env_config(); print('ok provider', c.provider)" 2>&1 | tail -1
echo "== README component test 1 (scraper, public page)"; $P -c "from tools.custom_tools import WebScraperTool; print(WebScraperTool()._run('https://python.org')[:120].replace(chr(10),' '))" 2>&1 | tail -2
echo "== README component test 2 (ingest)"; $P -c "import patch_llm; from rag.retriever import DocumentIngester; d = DocumentIngester(); print(d.ingest('Test content about LangGraph', 'test'))" 2>&1 | tail -2
echo "== README component test 3 (arXiv via local mcp, generic query)"; $P -c "from mcp_server.mcp_client import get_local_mcp_tools; tools = get_local_mcp_tools(); print(tools[0].run('LangGraph')[:150].replace(chr(10),' '))" 2>&1 | tail -2
echo "== README: standalone MCP server answers initialize + tools/list"
(printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"t","version":"0"}}}' '{"jsonrpc":"2.0","method":"notifications/initialized"}' '{"jsonrpc":"2.0","id":2,"method":"tools/list"}'; sleep 6) | timeout 20 $P mcp_server/research_mcp_server.py 2>$D/results/mcp_stderr.txt | cut -c1-160
echo "== CLI direct topic"; $P -c "import patch_llm, sys, main; sys.argv=['main.py','LangGraph']; main.main()" 2>&1 | tail -4
echo "== import warnings"; $P -W default -c "import main; from agents.research_graph import build_research_graph; build_research_graph()" 2>&1 | grep -i "warning" | sed "s#$S#\$S#g" | cut -c1-220 | sort | uniq | head -8
rm -f .env
