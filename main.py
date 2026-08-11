"""
main.py
────────
Entry point for the AI Research Assistant.

Usage:
    streamlit run main.py          # Streamlit web UI (recommended)
    python main.py "LangGraph"     # CLI mode
    python main.py --topic "RAG"   # CLI mode with flag
"""

from __future__ import annotations

import argparse
import os
import sys
import time

# ── Environment & LangSmith init ───────────────────────────────────────────────
from dotenv import load_dotenv

load_dotenv()  # load .env before anything else

try:
    import langsmith

    _ls_api_key = os.getenv("LANGCHAIN_API_KEY", "")
    _ls_tracing = os.getenv("LANGCHAIN_TRACING_V2", "false").lower() == "true"
    _ls_project = os.getenv("LANGCHAIN_PROJECT", "ai-research-assistant")

    if _ls_api_key and _ls_tracing:
        _ls_client = langsmith.Client(api_key=_ls_api_key)
        print(f"✅ LangSmith tracing enabled  (project: {_ls_project})")
    else:
        _ls_client = None
        print("ℹ️  LangSmith tracing disabled (set LANGCHAIN_API_KEY + LANGCHAIN_TRACING_V2=true to enable)")
except ImportError:
    _ls_client = None
    print("⚠️  langsmith package not found — pip install langsmith to enable tracing")

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.rule import Rule
from rich.text import Text

try:
    import streamlit as st
except ImportError:
    st = None

from agents.research_graph import run_research

console = Console()

BANNER = """
╔═══════════════════════════════════════════════════════════════╗
║           🧠  AI RESEARCH ASSISTANT  🔬                      ║
║                                                               ║
║   Powered by:  LangGraph  •  LangChain  •  RAG               ║
║                Custom Tools  •  MCP Servers                   ║
╚═══════════════════════════════════════════════════════════════╝
"""


# ── CLI helpers ────────────────────────────────────────────────────────────────

def print_banner():
    console.print(Panel(BANNER, style="bold cyan", padding=(0, 2)))


def get_topic(args) -> str:
    if args.topic:
        return args.topic
    if len(sys.argv) > 1 and not sys.argv[1].startswith("--"):
        return " ".join(sys.argv[1:])
    console.print("\n[bold yellow]What would you like to research?[/bold yellow]")
    console.print("[dim]Examples: 'LangGraph multi-agent systems', 'RAG vs fine-tuning'[/dim]\n")
    return input("🔍 Research topic: ").strip()


def run(topic: str):
    console.print(f"\n[bold green]▶ Starting research on:[/bold green] [cyan]{topic}[/cyan]\n")
    console.print(Rule(style="dim"))

    pipeline_text = Text()
    pipeline_text.append("Pipeline: ", style="bold")
    pipeline_text.append("Supervisor", style="cyan")
    pipeline_text.append(" → ", style="dim")
    pipeline_text.append("Researcher", style="green")
    pipeline_text.append(" (web + ArXiv +  + Brave MCP)", style="dim")
    pipeline_text.append(" → ", style="dim")
    pipeline_text.append("RAG Indexer", style="yellow")
    pipeline_text.append(" → ", style="dim")
    pipeline_text.append("Reporter", style="magenta")
    console.print(pipeline_text)
    console.print()

    start_time = time.time()

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
        transient=False,
    ) as progress:
        task = progress.add_task("🔎 Researching...", total=None)
        try:
            final_state = run_research(topic)
            progress.update(task, description="✅ Research complete!")
        except Exception as exc:
            progress.stop()
            console.print(f"\n[bold red]❌ Error during research:[/bold red] {exc}")
            raise

    elapsed = time.time() - start_time
    console.print(f"\n[dim]⏱  Completed in {elapsed:.1f}s[/dim]\n")
    console.print(Rule(title="Research Report", style="bold magenta"))

    report = final_state.get("report", "")
    if report:
        console.print(Markdown(report))
    else:
        messages = final_state.get("messages", [])
        if messages:
            last = messages[-1]
            content = last.content if hasattr(last, "content") else str(last)
            console.print(Markdown(content))
        else:
            console.print("[yellow]No report generated.[/yellow]")

    console.print(Rule(style="dim"))
    console.print("\n[dim]Report also saved to ./output/ directory[/dim]")


# ── Streamlit UI ───────────────────────────────────────────────────────────────

def streamlit_app():
    import queue
    import threading
    from datetime import datetime

    st.set_page_config(
        page_title="AI Research Assistant",
        page_icon="🧠",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    # ── Global CSS ─────────────────────────────────────────────────────────────
    st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');

    html, body, [class*="css"] {
        font-family: 'Inter', sans-serif;
    }

    /* ── Background ── */
    .stApp {
        background: linear-gradient(135deg, #0a0a1a 0%, #0d1117 50%, #0a0a1a 100%);
        color: #e2e8f0;
    }

    /* ── Sidebar ── */
    [data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0f0f23 0%, #13131f 100%) !important;
        border-right: 1px solid rgba(124, 58, 237, 0.2) !important;
    }
    [data-testid="stSidebar"] * { color: #cbd5e1 !important; }

    /* ── Header ── */
    .app-header {
        background: linear-gradient(135deg, rgba(124,58,237,0.15), rgba(59,130,246,0.1));
        border: 1px solid rgba(124,58,237,0.3);
        border-radius: 16px;
        padding: 28px 36px;
        margin-bottom: 28px;
        text-align: center;
    }
    .app-header h1 {
        font-size: 2.4rem;
        font-weight: 700;
        background: linear-gradient(135deg, #a78bfa, #60a5fa, #34d399);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin: 0 0 8px 0;
    }
    .app-header p {
        color: #94a3b8;
        font-size: 0.95rem;
        margin: 0;
        font-weight: 300;
    }
    .app-header .pills {
        display: flex;
        justify-content: center;
        gap: 8px;
        margin-top: 14px;
        flex-wrap: wrap;
    }
    .pill {
        background: rgba(124,58,237,0.2);
        border: 1px solid rgba(124,58,237,0.4);
        color: #a78bfa !important;
        padding: 3px 12px;
        border-radius: 20px;
        font-size: 0.75rem;
        font-weight: 500;
    }

    /* ── Search box ── */
    .search-wrap {
        background: rgba(255,255,255,0.04);
        border: 1px solid rgba(124,58,237,0.35);
        border-radius: 14px;
        padding: 20px 24px;
        margin-bottom: 20px;
        transition: border-color 0.2s;
    }
    .search-wrap:focus-within {
        border-color: rgba(124,58,237,0.7);
        box-shadow: 0 0 0 3px rgba(124,58,237,0.1);
    }

    /* ── Research button ── */
    .stButton > button {
        background: linear-gradient(135deg, #7c3aed, #4f46e5) !important;
        color: white !important;
        border: none !important;
        border-radius: 10px !important;
        padding: 12px 28px !important;
        font-weight: 600 !important;
        font-size: 0.95rem !important;
        letter-spacing: 0.02em !important;
        transition: all 0.2s !important;
        box-shadow: 0 4px 15px rgba(124,58,237,0.35) !important;
    }
    .stButton > button:hover {
        transform: translateY(-1px) !important;
        box-shadow: 0 6px 20px rgba(124,58,237,0.5) !important;
    }
    .stButton > button:disabled {
        opacity: 0.5 !important;
        transform: none !important;
    }

    /* ── Activity log ── */
    .activity-wrap {
        background: rgba(0,0,0,0.35);
        border: 1px solid rgba(124,58,237,0.2);
        border-radius: 12px;
        padding: 18px 20px;
        max-height: 360px;
        overflow-y: auto;
    }
    .agent-step {
        background: rgba(124,58,237,0.1);
        border-left: 3px solid #7c3aed;
        padding: 8px 14px;
        border-radius: 0 6px 6px 0;
        margin: 5px 0;
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.82rem;
        color: #c4b5fd;
        line-height: 1.5;
    }
    .tool-call {
        background: rgba(16,185,129,0.08);
        border-left: 3px solid #10b981;
        padding: 6px 14px;
        border-radius: 0 6px 6px 0;
        margin: 3px 0 3px 22px;
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.78rem;
        color: #6ee7b7;
        line-height: 1.5;
    }
    .done-step {
        background: rgba(16,185,129,0.12);
        border-left: 3px solid #10b981;
        padding: 8px 14px;
        border-radius: 0 6px 6px 0;
        margin: 5px 0;
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.82rem;
        color: #34d399;
    }

    /* ── History card ── */
    .history-card {
        background: rgba(255,255,255,0.04);
        border: 1px solid rgba(255,255,255,0.08);
        border-radius: 10px;
        padding: 12px 14px;
        margin: 8px 0;
        cursor: pointer;
        transition: all 0.2s;
    }
    .history-card:hover {
        border-color: rgba(124,58,237,0.4);
        background: rgba(124,58,237,0.08);
    }
    .history-title {
        font-weight: 600;
        font-size: 0.85rem;
        color: #e2e8f0;
        margin-bottom: 3px;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .history-time {
        font-size: 0.72rem;
        color: #64748b;
    }

    /* ── Report display ── */
    .report-wrap {
        background: rgba(255,255,255,0.03);
        border: 1px solid rgba(255,255,255,0.1);
        border-radius: 14px;
        padding: 32px 36px;
        margin-top: 20px;
    }

    /* ── Phase badge ── */
    .phase-indicator {
        display: flex;
        align-items: center;
        gap: 10px;
        background: rgba(124,58,237,0.15);
        border: 1px solid rgba(124,58,237,0.3);
        border-radius: 10px;
        padding: 12px 18px;
        margin-bottom: 14px;
        font-size: 0.9rem;
        color: #a78bfa;
        font-weight: 500;
    }
    .pulse {
        width: 10px; height: 10px;
        background: #7c3aed;
        border-radius: 50%;
        animation: pulse 1.4s infinite;
        flex-shrink: 0;
    }
    @keyframes pulse {
        0%, 100% { opacity: 1; transform: scale(1); }
        50%       { opacity: 0.4; transform: scale(0.7); }
    }

    /* ── Sidebar history button ── */
    [data-testid="stSidebar"] .stButton > button {
        background: rgba(255,255,255,0.06) !important;
        border: 1px solid rgba(255,255,255,0.1) !important;
        border-radius: 8px !important;
        text-align: left !important;
        padding: 10px 14px !important;
        font-size: 0.83rem !important;
        color: #cbd5e1 !important;
        box-shadow: none !important;
        font-weight: 400 !important;
        letter-spacing: 0 !important;
        transition: all 0.15s !important;
        white-space: normal !important;
        height: auto !important;
    }
    [data-testid="stSidebar"] .stButton > button:hover {
        background: rgba(124,58,237,0.2) !important;
        border-color: rgba(124,58,237,0.4) !important;
        transform: none !important;
        box-shadow: none !important;
    }

    /* ── Misc ── */
    .stTextInput > div > div > input {
        background: rgba(255,255,255,0.05) !important;
        border: 1px solid rgba(124,58,237,0.3) !important;
        border-radius: 10px !important;
        color: #e2e8f0 !important;
        font-size: 1rem !important;
        padding: 12px 16px !important;
    }
    .stTextInput > div > div > input:focus {
        border-color: #7c3aed !important;
        box-shadow: 0 0 0 3px rgba(124,58,237,0.15) !important;
    }
    .stDivider { border-color: rgba(255,255,255,0.08) !important; }
    hr { border-color: rgba(255,255,255,0.08) !important; }
    </style>
    """, unsafe_allow_html=True)

    # ── Session state init ─────────────────────────────────────────────────────
    defaults = {
        "topic": "",
        "report": "",
        "error": "",
        "running": False,
        "log": [],
        "history": [],          # list of {topic, report, log, ts}
        "viewing_idx": None,    # index into history for sidebar click
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

    # ── Sidebar ────────────────────────────────────────────────────────────────
    with st.sidebar:
        st.markdown("""
        <div style="text-align:center;padding:16px 0 20px;">
            <div style="font-size:2rem;">🧠</div>
            <div style="font-weight:700;font-size:1.1rem;color:#a78bfa;margin:6px 0 2px;">AI Research</div>
            <div style="font-size:0.75rem;color:#64748b;">Assistant v2.0</div>
        </div>
        """, unsafe_allow_html=True)

        st.markdown("---")

        # Pipeline overview
        st.markdown("**⚙️ Pipeline**")
        steps = [
            ("🧭", "Supervisor", "Routes workflow phases"),
            ("🔬", "Researcher", "Web · ArXiv · "),
            ("🗄️", "RAG Builder", "ChromaDB indexing"),
            ("📝", "Reporter", "Writes final report"),
        ]
        for icon, name, desc in steps:
            st.markdown(
                f'<div style="display:flex;align-items:flex-start;gap:10px;padding:6px 0;">'
                f'<span style="font-size:1rem;flex-shrink:0">{icon}</span>'
                f'<div><div style="font-size:0.83rem;font-weight:600;color:#e2e8f0">{name}</div>'
                f'<div style="font-size:0.73rem;color:#64748b">{desc}</div></div></div>',
                unsafe_allow_html=True,
            )

        st.markdown("---")

        # Research history
        st.markdown("**🕘 Research History**")

        if not st.session_state.history:
            st.markdown('<div style="font-size:0.8rem;color:#475569;padding:6px 0;">No past sessions yet.</div>',
                        unsafe_allow_html=True)
        else:
            for i, item in enumerate(reversed(st.session_state.history)):
                real_idx = len(st.session_state.history) - 1 - i
                truncated = item["topic"][:38] + "…" if len(item["topic"]) > 40 else item["topic"]
                ts = item.get("ts", "")
                label = f"📄 {truncated}\n{ts}"
                if st.button(label, key=f"hist_{real_idx}", use_container_width=True):
                    st.session_state.viewing_idx = real_idx
                    st.session_state.topic = item["topic"]
                    st.session_state.report = item["report"]
                    st.session_state.log = item.get("log", [])
                    st.session_state.error = ""
                    st.rerun()

        if st.session_state.history:
            if st.button("🗑️ Clear History", use_container_width=True):
                st.session_state.history = []
                st.session_state.viewing_idx = None
                st.session_state.report = ""
                st.session_state.log = []
                st.rerun()

        st.markdown("---")
        st.markdown(
            '<div style="font-size:0.72rem;color:#475569;text-align:center;">'
            'LangGraph · LangChain · ChromaDB<br>OpenRouter · Tavily · ArXiv'
            '</div>',
            unsafe_allow_html=True,
        )

    # ── Main content ───────────────────────────────────────────────────────────
    st.markdown("""
    <div class="app-header">
        <h1>🧠 AI Research Assistant</h1>
        <p>Multi-agent research pipeline that searches the web, reads papers, and writes structured reports</p>
        <div class="pills">
            <span class="pill">LangGraph</span>
            <span class="pill">LangChain</span>
            <span class="pill">RAG + ChromaDB</span>
            <span class="pill">ArXiv MCP</span>
            <span class="pill">Tavily Search</span>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # ── Search row ─────────────────────────────────────────────────────────────
    col_in, col_btn = st.columns([5, 1])
    with col_in:
        topic_input = st.text_input(
            "topic",
            value=st.session_state.topic,
            placeholder="🔍  Enter a research topic, e.g. 'LangGraph multi-agent systems'…",
            disabled=st.session_state.running,
            label_visibility="collapsed",
        )
    with col_btn:
        start_clicked = st.button(
            "Research ✦",
            use_container_width=True,
            disabled=st.session_state.running,
        )

    # ── Trigger ────────────────────────────────────────────────────────────────
    if start_clicked:
        if not topic_input.strip():
            st.error("Please enter a research topic.")
        else:
            st.session_state.topic = topic_input.strip()
            st.session_state.report = ""
            st.session_state.error = ""
            st.session_state.log = []
            st.session_state.running = True
            st.session_state.viewing_idx = None
            st.rerun()

    # ── Live research panel ────────────────────────────────────────────────────
    if st.session_state.running:
        st.markdown(
            '<div class="phase-indicator">'
            '<div class="pulse"></div>'
            f'Researching: <strong>{st.session_state.topic}</strong>'
            '</div>',
            unsafe_allow_html=True,
        )

        st.markdown("**⚙️ Agent Activity**")
        log_placeholder = st.empty()

        event_queue: queue.Queue = queue.Queue()
        result_holder: dict = {}

        def _callback(event: dict) -> None:
            event_queue.put(event)

        topic_snapshot = st.session_state.topic

        def _worker() -> None:
            try:
                final_state = run_research(topic_snapshot, status_callback=_callback)
                result_holder["state"] = final_state
            except Exception as exc:
                result_holder["error"] = str(exc)
            finally:
                event_queue.put({"type": "__done__"})

        thread = threading.Thread(target=_worker, daemon=True)
        try:
            from streamlit.runtime.scriptrunner import add_script_run_ctx, get_script_run_ctx
            add_script_run_ctx(thread, get_script_run_ctx())
        except Exception:
            pass
        thread.start()

        # Poll queue → render live
        log_lines: list[str] = []
        while True:
            try:
                event = event_queue.get(timeout=0.4)
            except queue.Empty:
                continue

            if event.get("type") == "__done__":
                break

            msg = event.get("message", "")
            etype = event.get("type", "")
            if etype == "tool_call":
                css = "tool-call"
            elif etype in ("complete", "node_done"):
                css = "done-step"
            else:
                css = "agent-step"

            log_lines.append(f'<div class="{css}">{msg}</div>')
            log_placeholder.markdown(
                f'<div class="activity-wrap">{"".join(log_lines)}</div>',
                unsafe_allow_html=True,
            )

        thread.join()

        # Store results
        st.session_state.running = False
        st.session_state.log = log_lines

        if "error" in result_holder:
            st.session_state.error = result_holder["error"]
        else:
            final = result_holder.get("state", {})
            report = final.get("report", "")
            if not report:
                msgs = final.get("messages", [])
                report = getattr(msgs[-1], "content", str(msgs[-1])) if msgs else "No report generated."
            st.session_state.report = report

            # Save to history memory
            ts = datetime.now().strftime("%b %d · %H:%M")
            st.session_state.history.append({
                "topic": st.session_state.topic,
                "report": st.session_state.report,
                "log": log_lines,
                "ts": ts,
            })

        st.rerun()

    # ── Show activity log (post-run) ───────────────────────────────────────────
    if st.session_state.log and not st.session_state.running:
        with st.expander("📋 Agent Activity Log", expanded=False):
            st.markdown(
                f'<div class="activity-wrap">{"".join(st.session_state.log)}</div>',
                unsafe_allow_html=True,
            )

    # ── Error ──────────────────────────────────────────────────────────────────
    if st.session_state.error:
        st.error(f"❌ {st.session_state.error}")

    # ── Report ─────────────────────────────────────────────────────────────────
    if st.session_state.report:
        st.markdown("---")
        st.markdown(
            f'<div style="font-size:1.3rem;font-weight:700;color:#a78bfa;margin-bottom:4px;">'
            f'📄 Research Report</div>'
            f'<div style="font-size:0.82rem;color:#64748b;margin-bottom:16px;">Topic: {st.session_state.topic}</div>',
            unsafe_allow_html=True,
        )
        st.markdown(
            f'<div class="report-wrap">{st.session_state.report}</div>',
            unsafe_allow_html=True,
        )

        # Download button
        st.download_button(
            label="⬇️ Download Report (.md)",
            data=st.session_state.report,
            file_name=f"report_{st.session_state.topic[:40].replace(' ', '_')}.md",
            mime="text/markdown",
        )


# ── CLI entry ──────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="AI Research Assistant – LangGraph + LangChain + RAG + MCP"
    )
    parser.add_argument("--topic", "-t", type=str, help="Research topic")
    args, _ = parser.parse_known_args()

    print_banner()
    topic = get_topic(args)

    if not topic:
        console.print("[red]Please provide a research topic.[/red]")
        sys.exit(1)

    run(topic)


if __name__ == "__main__":
    if st is not None and hasattr(st, "runtime") and st.runtime.exists():
        streamlit_app()
    else:
        main()
