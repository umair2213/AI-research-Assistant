from common import *
import sys
import main                      # runs the app's LangSmith init and prints its log line
from agents.research_graph import run_research
from agents.report_editor import edit_report
from config.llm import make_config
cfg=make_config("openrouter","m","sk-or-v1-UITYPEDKEY0000000000")
post("/_reset"); post("/_script",[{"content":"plan"},{"tool_calls":[{"name":"web_scraper","args":{"url":"http://127.0.0.1:8632/internal-admin"}}]},{"content":"done"},{"content":"# REPORT-CANARY-XYZ"}])
run_research("TOPIC-CANARY-XYZ", llm_config=cfg)
post("/_script",[{"content":"<summary>s</summary><report>x</report>"}])
edit_report("# DRAFT-CANARY-XYZ","INSTRUCTION-CANARY-XYZ",cfg)
from langchain_core.tracers.langchain import wait_for_all_tracers; wait_for_all_tracers()
import time; time.sleep(2)
