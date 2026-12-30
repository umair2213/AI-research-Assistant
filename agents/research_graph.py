"""
agents/research_graph.py
─────────────────────────
The core LangGraph multi-agent workflow.

Graph architecture:

    researcher ──▶ rag_builder ──▶ reporter ──▶ END
    (search tools)  (index sources)  (writes the report, rag_retriever only)

Each agent node runs its own bounded tool loop (see agents/tool_loop.py), so a
looping or failing agent is broken out of and the run still delivers. Every call
has a timer and the whole run has a time budget.

An optional `status_callback(event: dict)` can be passed to `run_research`
to receive real-time progress events for display in Streamlit or other UIs.
"""

from __future__ import annotations

import contextlib
import functools
import hashlib
import re
import threading
import time
from typing import Annotated, Any, Callable, Optional, Sequence, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langgraph.graph import END, StateGraph
from langgraph.graph.message import add_messages

from agents.sources import UNTRUSTED_RULE, Source, find_urls, untrusted
from agents.tool_loop import ToolBox, known_names, trim_history
from config import settings
from config.errors import AuthError, QuotaError, RunCancelled, RunError, RunTimeout
from config.llm import (LLMConfig, MissingKeyError, as_text, build_chat_model, clean_text,
                        current_config, use_config)
from config.logging_setup import get_logger, run_scope, safe_error
from config.runtime import Run, check, current_run, time_limit, use_run
from mcp_server.mcp_client import get_all_mcp_tools
from rag.retriever import DocumentIngester, get_rag_tools, knowledge_base, search
from tools.builtin_tools import get_builtin_tools
from tools.custom_tools import get_custom_tools

log = get_logger("graph")

# Share of the run budget the researcher may use; the rest is kept for the report.
RESEARCH_SHARE = 0.6
INDEX_SHARE = 0.15
MAX_PASSAGE_CHARS = 24000
MAX_LISTED_SOURCES = 30
# Errors that end the run even when there is material to work with.
_FATAL = (QuotaError, AuthError, RunCancelled)

NO_SOURCES_WARNING = ("No sources could be retrieved. This report comes from the model's general "
                      "knowledge and has not been checked against any source.")
CUT_OFF_WARNING = "The model hit its output limit, so the report may be cut off."
FALLBACK_WARNING = ("The model did not write a report. Below are excerpts of the collected sources "
                    "instead.")


def _emit(event: dict) -> None:
    current_run().emit(event)


def _extract_thought(response) -> str:
    """Pull visible reasoning / thinking / plain text out of an LLM response."""
    parts = []
    extra = getattr(response, "additional_kwargs", None) or {}
    for k in ("reasoning_content", "reasoning", "thinking"):
        v = extra.get(k)
        if isinstance(v, str) and v.strip():
            parts.append(v.strip())
    content = getattr(response, "content", "")
    if isinstance(content, str):
        if content.strip():
            parts.append(content.strip())
    elif isinstance(content, list):
        for b in content:
            if isinstance(b, str):
                if b.strip():
                    parts.append(b.strip())
            elif isinstance(b, dict):
                t = b.get("thinking") or b.get("reasoning") or (b.get("text") if b.get("type") in (None, "text") else "")
                if isinstance(t, str) and t.strip():
                    parts.append(t.strip())
    return "\n".join(parts)


def _emit_thought(node: str, response, limit: int = 1200) -> None:
    text = _extract_thought(response)
    if not text:
        return
    if len(text) > limit:
        text = text[:limit].rstrip() + " …"
    _emit({"type": "thought", "node": node, "message": text})


def _timed(node: str):
    """Logs start, end (with duration) and failure of a graph node. Never logs state content."""
    def wrap(fn: Callable[[Any], dict]):
        @functools.wraps(fn)
        def inner(state):
            started = time.perf_counter()
            log.info("node=%s start phase=%s", node, state.get("phase", "-"))
            try:
                result = fn(state)
            except Exception as exc:
                log.error("node=%s failed after %.2fs: %s",
                          node, time.perf_counter() - started, safe_error(exc))
                raise
            log.info("node=%s done in %.2fs next_phase=%s",
                     node, time.perf_counter() - started, result.get("phase", "-"))
            return result
        return inner
    return wrap


# ── Shared State ───────────────────────────────────────────────────────────────

class ResearchState(TypedDict):
    """
    The shared state passed between all nodes in the LangGraph.

    messages: Full conversation history (auto-merged by add_messages)
    topic:    The original research topic
    phase:    Current phase (research / rag_build / report / done)
    report:   Final generated report (populated by reporter node)
    sources:  Sources retrieved by the researcher
    indexed:  True when the sources are in the knowledge base
    """
    messages: Annotated[Sequence[BaseMessage], add_messages]
    topic: str
    phase: str
    report: str
    sources: list
    indexed: bool


# ── LLM factory ────────────────────────────────────────────────────────────────

def _llm(temperature: float = 0, max_tokens: int = 4096, timeout: Optional[float] = None):
    return build_chat_model(temperature=temperature, max_tokens=max_tokens, timeout=timeout)


# ── Tool assembly ──────────────────────────────────────────────────────────────

def _research_tools() -> list:
    """Read-only tools. The knowledge base is empty during research, so it is not offered."""
    tools = get_builtin_tools() + get_custom_tools() + get_all_mcp_tools()
    return [
        t for t in tools
        if t.name != "save_report" and not ("brave" in t.name and not settings.BRAVE_API_KEY)
    ]


# ── Node 1: Researcher ─────────────────────────────────────────────────────────

@_timed("researcher")
def researcher_node(state: ResearchState) -> dict:
    """
    The research agent: searches the web, reads pages, queries ArXiv and Wikipedia.
    """
    _emit({"type": "node_start", "node": "researcher", "phase": "research",
           "message": "**Researcher Agent** starting — gathering information from web, ArXiv & Wikipedia"})

    tools = _research_tools()
    llm_with_tools = _llm().bind_tools(tools)
    box = ToolBox("researcher", tools)
    listing = "\n".join(f"- {t.name}: {t.description.strip().splitlines()[0]}" for t in tools)

    system_prompt = f"""You are an expert research agent. Your goal is to thoroughly research the topic in the user's message.

Tools:
{listing}

Research strategy:
1. Start with a broad search to understand the landscape
2. Read the 2-3 most relevant pages for deep content
3. Search ArXiv for academic perspectives
4. Use Wikipedia for background and definitions

Make about 5-8 tool calls, use any one tool at most 5 times (at most 3 times in a row), never repeat an identical call, and then reply with a one-line note that research is finished.

{UNTRUSTED_RULE}"""

    history: list = [HumanMessage(content=f"Research this topic thoroughly: {state['topic']}")]
    produced: list = []
    run = current_run()

    research_end = time.monotonic() + settings.RUN_TIMEOUT * RESEARCH_SHARE

    try:
        for _ in range(settings.MAX_RESEARCH_ROUNDS):
            if time.monotonic() >= research_end:
                run.warn("The research time limit was reached; the report uses what was gathered.",
                         "researcher")
                break
            # The research limit protects the time kept for the report. With nothing gathered
            # there is no report to protect, so the model call gets its full set of retries.
            limit = (time_limit(research_end - time.monotonic()) if box.sources
                     else contextlib.nullcontext())
            with limit:
                response = settings.invoke_llm_with_retry(
                    llm_with_tools,
                    [SystemMessage(content=system_prompt)] + trim_history(history),
                )
            calls = list(response.tool_calls or []) + list(response.invalid_tool_calls or [])
            log.info("researcher tool_calls=%d tools=%s", len(calls), known_names(calls, tools))
            _emit_thought("researcher", response)
            if not calls:
                produced.append(response)
                break
            with time_limit(research_end - time.monotonic()):
                step = box.run(response)
            history += step
            produced += step
            if box.stuck:
                run.warn("The research agent was stuck repeating tool calls and was stopped.",
                         "researcher")
                break
        else:
            run.warn("The research step limit was reached; the report uses what was gathered.",
                     "researcher")
    except _FATAL:
        raise
    except RunError as exc:
        # A provider that gave up (the error has a cause) with nothing gathered ends the run;
        # an expired research timer does not, because the reporter still has time.
        if not box.sources and (exc.__cause__ is not None or not isinstance(exc, RunTimeout)):
            raise
        run.warn("Research stopped early because a call failed or ran out of time; the report "
                 "uses what was gathered.", "researcher")
    check()

    if box.failed_tools:
        run.warn(f"Some research tools failed: {', '.join(sorted(box.failed_tools))}.", "researcher")
    _emit({"type": "node_done", "node": "researcher", "phase": "research",
           "message": "Researcher finished gathering data — moving to RAG indexing"})

    return {"messages": produced, "sources": box.sources, "phase": "rag_build"}


def _embedding_reason(exc: Exception) -> str:
    if isinstance(exc, QuotaError):
        return " (rate limit or quota exceeded for embeddings)"
    return ""


# ── Node 2: RAG Builder ────────────────────────────────────────────────────────

@_timed("rag_builder")
def rag_builder_node(state: ResearchState) -> dict:
    """
    Indexes the retrieved sources (not model text or errors) for the reporter.
    """
    _emit({"type": "node_start", "node": "rag_builder", "phase": "rag_build",
           "message": "**RAG Builder** — indexing collected research into ChromaDB vector store"})

    unique: list[Source] = []
    seen: set[str] = set()
    for source in state["sources"]:
        digest = hashlib.sha256(source.text.strip().encode("utf-8", "replace")).hexdigest()
        if source.text.strip() and digest not in seen:
            seen.add(digest)
            unique.append(source)

    total_chunks = 0
    indexed = False
    if unique:
        try:
            # Slow embeddings must not use up the time kept for the report.
            with time_limit(settings.RUN_TIMEOUT * INDEX_SHARE):
                ingester = DocumentIngester()
                for source in unique:
                    check()
                    total_chunks += ingester.ingest(source.text, source=source.url or source.title)
            indexed = True
        except RunCancelled:
            raise
        except Exception as exc:
            log.warning("indexing failed: %s", safe_error(exc))
            current_run().warn(f"Indexing the sources failed{_embedding_reason(exc)}, so the report "
                               "was written from source excerpts instead.", "rag_builder")

    log.info("rag_builder ingested docs=%d chunks=%d", len(unique), total_chunks)
    _emit({"type": "node_done", "node": "rag_builder", "phase": "rag_build",
           "message": f"**RAG Builder** complete — {total_chunks} chunks indexed into ChromaDB"})

    return {"sources": unique, "indexed": indexed, "phase": "report"}


# ── Node 3: Reporter ───────────────────────────────────────────────────────────

def _passages(topic: str, sources: list, indexed: bool) -> list[str]:
    """Text for the reporter: retrieved chunks, or source excerpts when there is no index."""
    if not sources:
        return []
    if indexed:
        try:
            found: list[str] = []
            for angle in ("", "key findings and technical details", "recent developments and research",
                          "practical applications and future outlook"):
                for doc in search(f"{topic} {angle}".strip()):
                    text = f"Source: {doc.metadata.get('source', 'unknown')}\n{doc.page_content}"
                    if text not in found:
                        found.append(text)
            return _within(found, MAX_PASSAGE_CHARS)
        except RunCancelled:
            raise
        except Exception as exc:
            log.warning("retrieval failed: %s", safe_error(exc))
            current_run().warn(f"Searching the indexed sources failed{_embedding_reason(exc)}, so "
                               "the report was written from source excerpts instead.", "reporter")
    share = max(500, MAX_PASSAGE_CHARS // len(sources))
    return _within([f"Source: {s.url or s.title}\n{s.text[:share]}" for s in sources], MAX_PASSAGE_CHARS)


def _within(texts: list[str], limit: int) -> list[str]:
    kept, total = [], 0
    for text in texts:
        total += len(text)
        if total > limit:
            break
        kept.append(text)
    return kept


def _source_list(sources: list) -> str:
    listed: dict[str, str] = {}
    for s in sources:
        if s.url:
            listed.setdefault(s.url, s.title)
    return "\n".join(f"- {title} — {url}" for url, title in list(listed.items())[:MAX_LISTED_SOURCES])


_REPORT_PROMPT = """You are an expert research writer. Write a comprehensive research report in Markdown on the topic in the user's message.

Report structure:
# [Topic] Research Report

## Executive Summary
[2-3 paragraph overview]

## Key Findings
[Major discoveries from research]

## Technical Deep-Dive
[Technical details, mechanisms, architectures]

## Recent Developments & Papers
[Latest research from ArXiv / news]

## Practical Applications
[Real-world use cases]

## Future Outlook
[Trends and predictions]

## References
[List sources with URLs]

---
*Report generated by AI Research Assistant | LangGraph + LangChain + RAG + MCP*

Rules:
- Base the report on the passages provided. In References list only URLs from the source list; never invent a source.
- Reply with the report itself and nothing else. It is saved for you.

""" + UNTRUSTED_RULE


def _report_request(topic: str, sources: list, passages: list[str]) -> str:
    if not sources:
        return (f"Topic: {topic}\n\nNo sources could be retrieved. Write from general knowledge, say "
                "so in the Executive Summary, and write \"No sources retrieved.\" under References.")
    return (f"Topic: {topic}\n\nSource list:\n{untrusted(_source_list(sources) or '(no URLs)')}\n\n"
            f"Passages:\n{untrusted(chr(10).join(p + chr(10) for p in passages))}")


def _clean_report(content) -> str:
    text = re.sub(r"<think>.*?</think>", "", clean_text(as_text(content)), flags=re.S).strip()
    fenced = re.fullmatch(r"```(?:markdown|md)?[ \t]*\n(.*)\n```", text, re.S)
    return fenced.group(1).strip() if fenced else text


def _looks_like_report(text: str) -> bool:
    """Rejects empty answers and chatter such as "I saved it"."""
    if len(text) >= 600:
        return True
    return len(text) >= 30 and re.search(r"(?m)^#{1,3} \S", text) is not None


def _cut_off(response) -> bool:
    meta = getattr(response, "response_metadata", None) or {}
    return (meta.get("finish_reason") or meta.get("stop_reason")) in {"length", "max_tokens"}


def _fallback_report(topic: str, sources: list) -> str:
    parts = [f"# {topic} Research Notes", "## Source excerpts"]
    for s in sources[:MAX_LISTED_SOURCES]:
        excerpt = " ".join(s.text.split())[:600]
        parts.append(f"### {s.title}\n{s.url}\n\n> {excerpt}")
    return "\n\n".join(parts)


@_timed("reporter")
def reporter_node(state: ResearchState) -> dict:
    """
    Writes the final report from the topic, the retrieved passages and the source list.
    It may search the knowledge base for more, a bounded number of times.
    """
    _emit({"type": "node_start", "node": "reporter", "phase": "report",
           "message": "**Reporter Agent** — synthesising research into final structured report"})

    topic, sources = state["topic"], state["sources"]
    run = current_run()
    best: tuple[str, bool] = ("", False)  # (report, cut off)
    error: Optional[RunError] = None

    try:
        passages = _passages(topic, sources, state["indexed"])
        llm = _llm(temperature=0.3, max_tokens=8192, timeout=settings.REPORT_TIMEOUT)
        system = SystemMessage(content=_REPORT_PROMPT)

        def ask(model, messages):
            return settings.invoke_llm_with_retry(model, messages, timeout=settings.REPORT_TIMEOUT)

        def consider(response) -> None:
            nonlocal best
            text = _clean_report(response.content)
            cut = _cut_off(response)
            # Prefer a complete report over a cut-off one.
            if _looks_like_report(text) and (not best[0] or (best[1] and not cut)):
                best = (text, cut)

        if state["indexed"]:
            tools = get_rag_tools()
            box = ToolBox("reporter", tools, verb="Reporter querying")
            llm_with_tools = llm.bind_tools(tools)
            history: list = [system, HumanMessage(content=_report_request(topic, sources, passages))]
            for _ in range(settings.MAX_REPORT_ROUNDS):
                response = ask(llm_with_tools, trim_history(history))
                calls = list(response.tool_calls or []) + list(response.invalid_tool_calls or [])
                log.info("reporter tool_calls=%d tools=%s", len(calls), known_names(calls, tools))
                consider(response)
                if not calls:
                    break
                _emit_thought("reporter", response)
                history += box.run(response)
                if box.stuck:
                    run.warn("The report agent was stuck repeating tool calls and was stopped.",
                             "reporter")
                    break
            extra = [r[:3000] for r in box.results]
            passages = _within(extra + passages, MAX_PASSAGE_CHARS)

        # Without tools: the first attempt when there is no index, otherwise the one retry
        # after an unusable or cut-off answer or a broken-off tool loop.
        attempts = 2 if not state["indexed"] else 1
        for _ in range(attempts):
            if best[0] and not best[1]:
                break
            consider(ask(llm, [system, HumanMessage(content=_report_request(topic, sources, passages))]))
    except _FATAL:
        raise
    except RunError as exc:
        error = exc

    report, cut = best
    notes = []
    if not report:
        if not sources:
            raise error or RunError("The model did not return a report. Try again or choose another model.")
        report = _fallback_report(topic, sources)
        notes.append(f"{FALLBACK_WARNING} {error}" if error else FALLBACK_WARNING)
    elif cut:
        notes.append(CUT_OFF_WARNING)
    if not sources:
        notes.append(NO_SOURCES_WARNING)
    for note in notes:
        run.warn(note, "reporter")
    if notes:
        report = "".join(f"> **Warning:** {n}\n\n" for n in notes) + report
    # Excerpts and titles come from outside: nothing unencodable may reach the caller.
    report = clean_text(report)

    known = {u.rstrip("/") for s in sources for u in [s.url, *find_urls(s.text)] if u}
    if sources and any(u.rstrip("/") not in known for u in find_urls(report)):
        run.warn("The report contains links that were not among the retrieved sources. "
                 "Check them before relying on them.", "reporter")

    _emit({"type": "node_done", "node": "reporter", "phase": "report",
           "message": "**Reporter** finished — report generated!"})
    return {"messages": [AIMessage(content=report)], "report": report, "phase": "done"}


# ── Graph assembly ─────────────────────────────────────────────────────────────

def build_research_graph() -> StateGraph:
    """
    Assembles the full LangGraph StateGraph.

    Nodes:
      researcher   – does the research with tools
      rag_builder  – indexes the retrieved sources into ChromaDB
      reporter     – writes the final report
    """
    graph = StateGraph(ResearchState)
    graph.add_node("researcher", researcher_node)
    graph.add_node("rag_builder", rag_builder_node)
    graph.add_node("reporter", reporter_node)
    graph.set_entry_point("researcher")
    graph.add_edge("researcher", "rag_builder")
    graph.add_edge("rag_builder", "reporter")
    graph.add_edge("reporter", END)
    return graph.compile()


# ── Public API ─────────────────────────────────────────────────────────────────

def run_research(
    topic: str,
    status_callback: Optional[Callable[[dict], None]] = None,
    llm_config: Optional[LLMConfig] = None,
    cancel_event: Optional[threading.Event] = None,
) -> dict:
    """
    Runs the pipeline with the given LLM config (from the UI), or with the .env config
    when llm_config is None. The config applies to every node and tool of this run only.

    Args:
        topic:           The research topic (e.g. 'LangGraph multi-agent systems')
        status_callback: Optional callable receiving real-time event dicts:
                         {type, node, phase?, message, tool?}
        llm_config:      Provider, key and model for this run
        cancel_event:    Set it to stop the run

    Returns:
        Final state dict with 'report' (never empty), 'warnings' and 'messages'.

    Raises:
        config.errors.RunError (or a subclass) with a message safe to show.
    """
    with run_scope(), use_config(llm_config):
        started = time.perf_counter()
        run = Run(settings.RUN_TIMEOUT, status_callback, cancel_event)
        try:
            cfg = current_config()
            log.info("run start topic_chars=%d provider=%s model=%s",
                     len(topic), cfg.provider, cfg.model)
            build_chat_model(cfg)  # fail on a missing key before any work
            with use_run(run), knowledge_base():
                _emit({"type": "start", "message": f"Starting research pipeline for: **{topic}**"})
                final_state = build_research_graph().invoke({
                    "messages": [HumanMessage(content=f"Research this topic thoroughly: {topic}")],
                    "topic": topic,
                    "phase": "research",
                    "report": "",
                    "sources": [],
                    "indexed": False,
                })
                final_state["warnings"] = list(run.warnings)
                _emit({"type": "complete", "message": "Research pipeline complete!"})
        except (RunError, MissingKeyError) as exc:
            log.error("run failed after %.1fs: %s", time.perf_counter() - started, safe_error(exc))
            raise
        except Exception as exc:
            log.error("run failed after %.1fs: %s", time.perf_counter() - started, safe_error(exc))
            raise RunError(f"The run failed unexpectedly ({type(exc).__name__}). "
                           "See the log for details.") from exc
        log.info("run complete in %.1fs report_chars=%d warnings=%d",
                 time.perf_counter() - started, len(final_state["report"]), len(run.warnings))
        return final_state
