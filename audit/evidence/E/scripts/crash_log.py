from common import *
import patch_llm  # noqa
from config.llm import make_config
import agents.research_graph as rg
reset(); mode(researcher_tools=[{"name": "save_report", "args": {"content": "# r", "topic": "CI/CD"}}])
try:
    rg.run_research("t", llm_config=make_config("openrouter", "m", "sk-user-key-000000000000"))
except Exception:
    pass
