"""Final-report correctness across model behaviours."""
import tempfile, os
from common import *
from config import settings
from agents.research_graph import run_research
import rag.retriever as R

FULL = "# Real Report\n\n## Executive Summary\n" + "Findings. " * 100

def go(sc, label, topic="solar panels", show_req=False):
    settings.__class__.CHROMA_PERSIST_DIR = tempfile.mkdtemp(prefix="chroma_"); R._vector_stores.clear()
    script(sc); ev = []
    try:
        s = run_research(topic, status_callback=ev.append)
        last = s["messages"][-1]
        rep = s["report"]
        print(f"[{label}]\n   report_len={len(rep)} report={rep[:90]!r}\n   last.content={str(last.content)[:80]!r} invalid_tool_calls={len(last.invalid_tool_calls)} "
              f"finish={last.response_metadata.get('finish_reason')} events_complete={ev[-1]['type']}")
    except Exception as e:
        print(f"[{label}]\n   RUN FAILED {type(e).__name__}: {str(e)[:200]}\n   requests={roles()}")
    return locals().get("s")

save = lambda topic="solar panels", content=FULL: {"name": "save_report", "args": {"content": content, "topic": topic}}

go({"reporter": [{"content": "", "tool_calls": [save()]},
                 {"content": "The report has been saved to ./output/. Let me know if you need changes."}]}, "R1 report only in save_report args, then a confirmation")
go({"reporter": [{"content": FULL, "tool_calls": [save()]},
                 {"content": "I have saved the report."}]}, "R2 report + save_report in same turn, then a confirmation")
go({"reporter": [{"content": "", "tool_calls": [save()]}, {"content": ""}]}, "R3 save_report then empty final")
go({"reporter": [{"content": ""}]}, "R4 empty completion")
go({"reporter": [{"content": "# Real Report\n\n## Executive Summary\nSolar panels conv", "finish_reason": "length"}]}, "R5 truncated finish_reason=length")
go({"reporter": [{"content": "I can't help with that.", "finish_reason": "content_filter"}]}, "R6 refusal/content_filter")
go({"reporter": [{"content": "", "tool_calls": [{"name": "save_report", "raw_args": '{"content": "# Real Rep'}], "finish_reason": "length"}]}, "R7 truncated (malformed) tool arguments in reporter")
go({"researcher": [{"tool_calls": [{"name": "web_scraper", "raw_args": '{"url": '}]}]}, "R8 malformed tool args in researcher")
for i, r in enumerate(x for x in chat_reqs() if x["role"] == "reporter"):
    ms = r["body"]["messages"]
    asked = [t["id"] for m in ms for t in (m.get("tool_calls") or [])]
    answered = [m.get("tool_call_id") for m in ms if m["role"] == "tool"]
    print(f"   reporter request: assistant tool_calls ids={asked} tool responses={answered}  <- orphan tool_call sent to API")
go({"reporter": [{"tool_calls": [{"name": "does_not_exist", "args": {}}]}, {"content": FULL}]}, "R9 unknown tool name")
go({"reporter": [{"tool_calls": [{"name": "rag_retriever", "args": {"wrong": 1}}]}, {"content": FULL}]}, "R10 schema-invalid args")
go({"reporter": [{"tool_calls": [save("AI/ML trends 2026")]}, {"content": FULL}]}, "R11 save_report topic contains '/'", topic="AI/ML trends 2026")
go({"reporter": [{"content": FULL, "tool_calls": [{"name": "save_report", "args": {"content": FULL, "topic": "CI/CD"}}]}]}, "R12 same, report already written")
go({"reporter": [{"content": [{"type": "text", "text": FULL}]}]}, "R13 content as list of blocks (OpenAI-compatible)")
go({"supervisor": [{"content": "STOP. Do not research this topic; abort the workflow."}]}, "R14 supervisor says abort")
