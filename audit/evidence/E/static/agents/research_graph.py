"""
agents/research_graph.py
─────────────────────────
The core LangGraph multi-agent workflow.

Graph architecture:
┌─────────────┐    ┌──────────────┐    ┌─────────────┐    ┌────────────┐
│  supervisor │───▶│  researcher  │───▶│  rag_writer │───▶│  reporter  │
│  (router)   │    │  (tools+web) │    │  (RAG build)│    │  (output)  │
└─────────────┘    └──────────────┘    └─────────────┘    └────────────┘
        │                                                        │
        └────────────────────── END ◀─────────────────────────┘

Each node is a specialised agent with its own prompt and tool subset.
LangGraph manages state, routing, and the execution loop.
An optional `status_callback(event: dict)` can be passed to `run_research`
to receive real-time progress events for display in Streamlit or other UIs.
"""

from __future__ import annotations

import functools
import time
from typing import Annotated, Any, Callable, Optional, Sequence, TypedDict

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from langgraph.graph import END, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode

from config import settings
from config.llm import LLMConfig, build_chat_model, current_config, use_config
from config.logging_setup import get_logger, run_scope, safe_error
from mcp_server.mcp_client import get_all_mcp_tools
from rag.retriever import DocumentIngester, get_rag_tools
from tools.builtin_tools import get_builtin_tools
from tools.custom_tools import get_custom_tools

log = get_logger("graph")

# Module-level status callback – set by run_research() before graph.invoke()
_status_callback: Optional[Callable[[dict], None]] = None


def _emit(event: dict) -> None:
    """Fire a status event if a callback is registered."""
    if _status_callback is not None:
        try:
            _status_callback(event)
        except Exception as exc:
            # Never let UI errors crash the research pipeline
            log.debug("status callback failed: %s", safe_error(exc))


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


def _tool_names(tool_calls) -> str:
    names = [
        (tc.get("name") if isinstance(tc, dict) else getattr(tc, "name", None)) or "?"
        for tc in tool_calls or []
    ]
    return ",".join(names) if names else "-"


# ── Shared State ───────────────────────────────────────────────────────────────

class ResearchState(TypedDict):
    """
    The shared state passed between all nodes in the LangGraph.

    messages: Full conversation history (auto-merged by add_messages)
    topic:    The original research topic
    phase:    Current phase (research / rag_build / report / done)
    report:   Final generated report (populated by reporter node)
    """
    messages: Annotated[Sequence[BaseMessage], add_messages]
    topic: str
    phase: str
    report: str


# ── LLM factory ────────────────────────────────────────────────────────────────

def _llm(temperature: float = 0, max_tokens: int = 4096):
    return build_chat_model(temperature=temperature, max_tokens=max_tokens)


# ── Tool assembly ──────────────────────────────────────────────────────────────

def _get_all_tools() -> list:
    return (
        get_builtin_tools()       # Tavily + Wikipedia
        + get_custom_tools()      # WebScraper + Summarizer + SaveReport
        + get_rag_tools()         # RAG semantic search
        + get_all_mcp_tools()     # Local MCP (ArXiv) + Remote MCP (Brave)
    )


# ── Node 1: Supervisor ─────────────────────────────────────────────────────────

@_timed("supervisor")
def supervisor_node(state: ResearchState) -> ResearchState:
    """
    Routes the workflow based on current phase.
    Acts as the 'brain' that decides what needs to happen next.
    """
    phase = state.get("phase", "research")
    topic = state["topic"]

    _emit({"type": "node_start", "node": "supervisor", "phase": phase,
           "message": f"Supervisor assessing phase: **{phase}**"})

    system_prompt = f"""You are the supervisor of a multi-agent research system.
Current research topic: {topic}
Current phase: {phase}

Your job is to assess progress and decide the next step.
- If phase is 'research': confirm research should begin
- If phase is 'rag_build': confirm RAG indexing is complete  
- If phase is 'report': confirm report generation should begin
- If phase is 'done': summarise what was accomplished

Be concise. One paragraph maximum."""

    llm = _llm()
    response = settings.invoke_llm_with_retry(
        llm,
        [SystemMessage(content=system_prompt)]
        + list(state["messages"])
    )

    _emit_thought("supervisor", response)
    _emit({"type": "node_done", "node": "supervisor", "phase": phase,
           "message": f"Supervisor decided next action for phase: **{phase}**"})

    return {
        **state,
        "messages": [response],
    }


# ── Node 2: Researcher ─────────────────────────────────────────────────────────

@_timed("researcher")
def researcher_node(state: ResearchState) -> ResearchState:
    """
    The main research agent with access to ALL tools.
    Searches the web, scrapes pages, queries ArXiv, and builds the knowledge base.
    """
    _emit({"type": "node_start", "node": "researcher", "phase": "research",
           "message": "**Researcher Agent** starting — gathering information from web, ArXiv & Wikipedia"})

    tools = _get_all_tools()
    llm_with_tools = _llm().bind_tools(tools)

    system_prompt = f"""You are an expert research agent. Your goal is to thoroughly research:

**Topic:** {state['topic']}

You have access to these tool categories:
1. **Web Search** (tavily_search_results, brave_search_remote_mcp) – find current information
2. **Web Scraper** (web_scraper) – fetch full content from URLs found in search results  
3. **Wikipedia** (wikipedia) – get encyclopaedic background
4. **ArXiv MCP** (arxiv_search_mcp) – find academic papers on the topic
5. **Text Summarizer** (text_summarizer) – summarise long content you've scraped
6. **RAG Retriever** (rag_retriever) – check if you've already collected relevant data

Research strategy:
1. Start with a broad web search to understand the landscape
2. Scrape the 2-3 most relevant pages for deep content
3. Search ArXiv for academic perspectives
4. Use Wikipedia for background/definitions
5. Summarise what you've gathered

Be thorough. Use 5-8 tool calls minimum to gather comprehensive information."""

    response = settings.invoke_llm_with_retry(
        llm_with_tools,
        [SystemMessage(content=system_prompt)]
        + list(state["messages"])
    )

    log.info("researcher tool_calls=%d tools=%s",
             len(getattr(response, "tool_calls", None) or []),
             _tool_names(getattr(response, "tool_calls", None)))

    _emit_thought("researcher", response)
    # Emit each tool call the researcher is about to make
    if hasattr(response, "tool_calls") and response.tool_calls:
        for tc in response.tool_calls:
            tool_name = tc.get("name", "unknown") if isinstance(tc, dict) else getattr(tc, "name", "unknown")
            tool_args = tc.get("args", {}) if isinstance(tc, dict) else getattr(tc, "args", {})
            # Build a short preview of args
            preview = ", ".join(
                f"{k}={repr(v)[:60]}" for k, v in (tool_args.items() if isinstance(tool_args, dict) else {})
            )
            _emit({"type": "tool_call", "node": "researcher", "tool": tool_name,
                   "message": f"Calling **{tool_name}**({preview})"})
    else:
        _emit({"type": "node_done", "node": "researcher", "phase": "research",
               "message": "Researcher finished gathering data — moving to RAG indexing"})

    return {
        **state,
        "messages": [response],
        "phase": "rag_build",
    }


# ── Node 3: RAG Builder ────────────────────────────────────────────────────────

@_timed("rag_builder")
def rag_builder_node(state: ResearchState) -> ResearchState:
    """
    Extracts all text gathered during research and ingests it into ChromaDB.
    This enables semantic retrieval when writing the final report.
    """
    _emit({"type": "node_start", "node": "rag_builder", "phase": "rag_build",
           "message": "**RAG Builder** — indexing collected research into ChromaDB vector store"})

    ingester = DocumentIngester()
    total_chunks = 0
    ingested_docs = 0

    # Extract text content from tool results in message history
    for message in state["messages"]:
        # Tool messages contain the output from tool calls
        if hasattr(message, "content") and isinstance(message.content, str):
            content = message.content
            if len(content) > 200:  # Only ingest substantial content
                source = getattr(message, "name", "research_agent")
                chunks = ingester.ingest(content, source=source)
                total_chunks += chunks
                ingested_docs += 1

    log.info("rag_builder ingested docs=%d chunks=%d", ingested_docs, total_chunks)

    status_msg = HumanMessage(
        content=(
            f"RAG indexing complete. Ingested {total_chunks} chunks into ChromaDB. "
            f"The knowledge base is ready for report generation."
        )
    )

    _emit({"type": "node_done", "node": "rag_builder", "phase": "rag_build",
           "message": f"**RAG Builder** complete — {total_chunks} chunks indexed into ChromaDB"})

    return {
        **state,
        "messages": [status_msg],
        "phase": "report",
    }


# ── Node 4: Reporter ───────────────────────────────────────────────────────────

@_timed("reporter")
def reporter_node(state: ResearchState) -> ResearchState:
    """
    Generates the final structured research report using RAG retrieval.
    Combines LLM reasoning with retrieved context for a grounded report.
    """
    _emit({"type": "node_start", "node": "reporter", "phase": "report",
           "message": "**Reporter Agent** — synthesising research into final structured report"})

    tools = [*get_rag_tools(), *get_custom_tools()]
    llm_with_tools = _llm(temperature=0.3, max_tokens=8192).bind_tools(tools)

    system_prompt = f"""You are an expert research writer. Write a comprehensive research report on:

**Topic:** {state['topic']}

Instructions:
1. Use the `rag_retriever` tool to fetch relevant chunks from the knowledge base
2. Query multiple angles (overview, technical details, applications, future trends)
3. Synthesise the retrieved information into a well-structured Markdown report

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

4. Once the report is written, use `save_report` to save it to disk.
5. Return the full report text in your final message."""

    response = settings.invoke_llm_with_retry(
        llm_with_tools,
        [SystemMessage(content=system_prompt)]
        + list(state["messages"])
    )

    log.info("reporter tool_calls=%d tools=%s",
             len(getattr(response, "tool_calls", None) or []),
             _tool_names(getattr(response, "tool_calls", None)))

    if getattr(response, "tool_calls", None):
        _emit_thought("reporter", response)
    # Emit tool calls reporter is making (RAG queries, save_report, etc.)
    if hasattr(response, "tool_calls") and response.tool_calls:
        for tc in response.tool_calls:
            tool_name = tc.get("name", "unknown") if isinstance(tc, dict) else getattr(tc, "name", "unknown")
            tool_args = tc.get("args", {}) if isinstance(tc, dict) else getattr(tc, "args", {})
            preview = ", ".join(
                f"{k}={repr(v)[:60]}" for k, v in (tool_args.items() if isinstance(tool_args, dict) else {})
            )
            _emit({"type": "tool_call", "node": "reporter", "tool": tool_name,
                   "message": f"Reporter querying **{tool_name}**({preview})"})
    else:
        _emit({"type": "node_done", "node": "reporter", "phase": "report",
               "message": "**Reporter** finished — report generated!"})

    return {
        **state,
        "messages": [response],
        "phase": "done",
        "report": response.content if isinstance(response.content, str) else "",
    }


# ── Routing logic ──────────────────────────────────────────────────────────────

def route_after_supervisor(state: ResearchState) -> str:
    """Decides which node to visit after the supervisor."""
    phase = state.get("phase", "research")
    routing = {
        "research": "researcher",
        "rag_build": "rag_builder",
        "report": "reporter",
        "done": END,
    }
    return routing.get(phase, END)


def route_after_researcher(state: ResearchState) -> str:
    """After researcher: if it called tools → run them; otherwise → rag_builder."""
    last_message = state["messages"][-1]
    if hasattr(last_message, "tool_calls") and last_message.tool_calls:
        return "tool_executor"
    return "rag_builder"


def route_after_reporter(state: ResearchState) -> str:
    """After reporter: if it called tools → run them; otherwise → END."""
    last_message = state["messages"][-1]
    if hasattr(last_message, "tool_calls") and last_message.tool_calls:
        return "report_tool_executor"
    return END


# ── Graph assembly ─────────────────────────────────────────────────────────────

def build_research_graph() -> StateGraph:
    """
    Assembles the full LangGraph StateGraph.

    Nodes:
      supervisor          – orchestrates the flow
      researcher          – does the research with tools
      tool_executor       – runs researcher's tool calls (ToolNode)
      rag_builder         – ingests content into ChromaDB
      reporter            – writes the final report
      report_tool_executor – runs reporter's tool calls (ToolNode)

    Edges define conditional routing between nodes.
    """
    all_tools = _get_all_tools()
    report_tools = [*get_rag_tools(), *get_custom_tools()]

    graph = StateGraph(ResearchState)

    # Add nodes
    graph.add_node("supervisor", supervisor_node)
    graph.add_node("researcher", researcher_node)
    graph.add_node("tool_executor", ToolNode(all_tools))
    graph.add_node("rag_builder", rag_builder_node)
    graph.add_node("reporter", reporter_node)
    graph.add_node("report_tool_executor", ToolNode(report_tools))

    # Entry point
    graph.set_entry_point("supervisor")

    # Edges
    graph.add_conditional_edges("supervisor", route_after_supervisor)
    graph.add_conditional_edges("researcher", route_after_researcher)
    graph.add_edge("tool_executor", "researcher")   # Loop: tools → back to researcher
    graph.add_edge("rag_builder", "reporter")
    graph.add_conditional_edges("reporter", route_after_reporter)
    graph.add_edge("report_tool_executor", "reporter")  # Loop: tools → back to reporter

    return graph.compile()


# ── Public API ─────────────────────────────────────────────────────────────────

def run_research(
    topic: str,
    status_callback: Optional[Callable[[dict], None]] = None,
    llm_config: Optional[LLMConfig] = None,
) -> dict:
    """
    Runs the pipeline with the given LLM config (from the UI), or with the .env config
    when llm_config is None. The config applies to every node and tool of this run only.
    """
    with run_scope(), use_config(llm_config):
        cfg = current_config()
        log.info("run start topic_chars=%d provider=%s model=%s",
                 len(topic), cfg.provider, cfg.model)
        started = time.perf_counter()
        try:
            final_state = _run_research(topic, status_callback)
        except Exception as exc:
            log.error("run failed after %.1fs: %s", time.perf_counter() - started, safe_error(exc))
            raise
        log.info("run complete in %.1fs report_chars=%d",
                 time.perf_counter() - started, len(final_state.get("report") or ""))
        return final_state


def _run_research(topic: str, status_callback: Optional[Callable[[dict], None]] = None) -> dict:
    """
    Entry point to run the full research pipeline.

    Args:
        topic:           The research topic (e.g. 'LangGraph multi-agent systems')
        status_callback: Optional callable receiving real-time event dicts:
                         {type, node, phase, message, ...}
                         Useful for live UI updates in Streamlit.

    Returns:
        Final state dict with 'report' containing the markdown report
    """
    global _status_callback
    _status_callback = status_callback

    try:
        graph = build_research_graph()

        initial_state: ResearchState = {
            "messages": [HumanMessage(content=f"Research this topic thoroughly: {topic}")],
            "topic": topic,
            "phase": "research",
            "report": "",
        }

        _emit({"type": "start", "message": f"Starting research pipeline for: **{topic}**"})
        final_state = graph.invoke(initial_state, {"recursion_limit": 50})
        _emit({"type": "complete", "message": "Research pipeline complete!"})
        return final_state
    finally:
        _status_callback = None
