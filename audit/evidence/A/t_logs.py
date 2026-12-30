from common import *
from agents.research_graph import run_research
from config.llm import make_config
cfg=make_config("openrouter","m","sk-or-v1-UITYPEDKEY0000000000")
post("/_reset"); post("/_script",[{"content":"THOUGHT-CANARY"},{"tool_calls":[{"name":"web_scraper","args":{"url":"http://127.0.0.1:8632/internal-admin?q=URL-CANARY"}},{"name":"web_scraper","args":{"url":"http://127.0.0.1:1/URL-CANARY"}},{"name":"web_scraper","args":{"wrong":"ARG-CANARY"}}]},{"content":"done"},{"content":"# REPORT-CANARY"}])
run_research("TOPIC-CANARY",llm_config=cfg)
