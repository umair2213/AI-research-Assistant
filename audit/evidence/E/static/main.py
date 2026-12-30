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
import html
import json
import os
import re
import sys
import time
from pathlib import Path

# ── Environment & LangSmith init ───────────────────────────────────────────────
from dotenv import load_dotenv

load_dotenv()  # load .env before anything else

from config.logging_setup import get_logger, redact, safe_error, setup_logging  # noqa: E402

setup_logging()
log = get_logger("app")

try:
    import langsmith

    _ls_api_key = os.getenv("LANGCHAIN_API_KEY", "")
    _ls_tracing = os.getenv("LANGCHAIN_TRACING_V2", "false").lower() == "true"
    _ls_project = os.getenv("LANGCHAIN_PROJECT", "AI-Research-Assistant")

    if _ls_api_key and _ls_tracing:
        _ls_client = langsmith.Client(api_key=_ls_api_key)
        log.info("langsmith tracing enabled project=%s", _ls_project)
    else:
        _ls_client = None
        log.info("langsmith tracing disabled (LANGCHAIN_API_KEY and LANGCHAIN_TRACING_V2 not both set)")
except ImportError:
    _ls_client = None
    log.warning("langsmith package not installed; tracing unavailable")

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

from agents.report_editor import edit_report
from agents.research_graph import run_research
from config.llm import PROVIDERS, env_config, env_key_for, make_config

console = Console()

BANNER = """
AI RESEARCH ASSISTANT

Powered by:  LangGraph  |  LangChain  |  RAG
             Custom Tools  |  MCP Servers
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
    return input("Research topic: ").strip()


def run(topic: str):
    console.print(f"\n[bold green]Starting research on:[/bold green] [cyan]{topic}[/cyan]\n")
    console.print(Rule(style="dim"))

    pipeline_text = Text()
    pipeline_text.append("Pipeline: ", style="bold")
    pipeline_text.append("Supervisor", style="cyan")
    pipeline_text.append(" → ", style="dim")
    pipeline_text.append("Researcher", style="green")
    pipeline_text.append(" (web + ArXiv + Brave MCP)", style="dim")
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
        task = progress.add_task("Researching...", total=None)
        try:
            final_state = run_research(topic)
            progress.update(task, description="Research complete")
        except Exception as exc:
            progress.stop()
            log.error("cli run failed: %s", safe_error(exc))
            console.print(f"\n[bold red]Error during research:[/bold red] {redact(str(exc))}")
            raise

    elapsed = time.time() - start_time
    console.print(f"\n[dim]Completed in {elapsed:.1f}s[/dim]\n")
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

# Card, chip and hero styling that config.toml cannot express.
# Base colours, fonts and radii live in .streamlit/config.toml.
APP_CSS = """
<style>
:root {
    --indigo: #3B3590;
    --indigo-deep: #2E2A78;
    --chip: #DDE3F5;
    --card: #FFFFFF;
    --muted: #8A8FA8;
    --shadow: 0 2px 4px rgba(46,42,120,0.06), 0 14px 32px -10px rgba(46,42,120,0.28);
    --shadow-hover: 0 4px 8px rgba(46,42,120,0.08), 0 26px 46px -12px rgba(46,42,120,0.38);
    --ease: cubic-bezier(.22,.8,.3,1);
}
@keyframes ara-rise { from { opacity: 0; transform: translateY(14px); } to { opacity: 1; transform: none; } }
@keyframes ara-slide { from { opacity: 0; transform: translateX(-14px); } to { opacity: 1; transform: none; } }
@keyframes ara-float { 0%,100% { transform: translate(0,0); } 50% { transform: translate(-14px,12px); } }

.stApp { background: linear-gradient(180deg, #DDE2F2 0%, #E4E8F5 100%); }
[data-testid="stHeader"] { background: transparent; }
.block-container { max-width: 880px; padding-top: 2rem; padding-bottom: 4rem; }

/* Hero banner (like the indigo task screen header) */
.ara-hero {
    position: relative;
    overflow: hidden;
    background: linear-gradient(135deg, #4640A8 0%, #3B3590 55%, #2E2A78 100%);
    color: #fff;
    border-radius: 28px;
    padding: 28px 30px 30px;
    margin-bottom: 1.4rem;
    box-shadow: 0 24px 44px -16px rgba(46,42,120,0.55);
    animation: ara-rise .6s var(--ease) both;
}
.ara-hero::before, .ara-hero::after {
    content: ""; position: absolute; border-radius: 50%;
    background: rgba(255,255,255,0.07);
}
.ara-hero::before { width: 220px; height: 220px; right: -60px; top: -90px; animation: ara-float 9s ease-in-out infinite; }
.ara-hero::after  { width: 160px; height: 160px; right: 90px; bottom: -100px; animation: ara-float 11s ease-in-out infinite reverse; }
.ara-hero small { opacity: .7; font-size: .8rem; letter-spacing: .04em; text-transform: uppercase; }
.ara-hero h1 { color: #fff !important; font-size: 1.9rem; margin: 6px 0 4px; padding: 0; }
.ara-hero p { margin: 0; opacity: .75; font-size: .95rem; position: relative; }

/* Sidebar: white panel, rounded on the right */
[data-testid="stSidebar"] {
    background: #EEF1FB;
    border-radius: 0 28px 28px 0;
    box-shadow: 10px 0 36px -16px rgba(46,42,120,0.35);
}

/* Buttons: soft chip style; primary is solid indigo pill */
.stButton > button,
.stDownloadButton > button,
[data-testid="stFormSubmitButton"] > button {
    border-radius: 999px;
    border: none;
    background: var(--chip);
    color: var(--indigo);
    font-weight: 600;
    box-shadow: none;
    transition: transform .25s var(--ease), box-shadow .25s var(--ease), background .2s ease;
}
.stButton > button:hover,
.stDownloadButton > button:hover {
    background: #cdd5f0;
    color: var(--indigo-deep);
    transform: translateY(-2px);
    box-shadow: 0 10px 20px -8px rgba(46,42,120,0.35);
}
.stButton > button:active,
.stDownloadButton > button:active,
[data-testid="stFormSubmitButton"] > button:active { transform: translateY(0) scale(.97); }
.stButton > button:focus-visible,
[data-testid="stFormSubmitButton"] > button:focus-visible {
    outline: 2px solid var(--indigo);
    outline-offset: 2px;
}
.stButton > button:disabled,
[data-testid="stFormSubmitButton"] > button:disabled { opacity: .5; }

[data-testid="stFormSubmitButton"] > button[kind="primaryFormSubmit"],
.stButton > button[kind="primary"] {
    background: var(--indigo);
    color: #fff;
    box-shadow: 0 12px 24px -8px rgba(59,53,144,0.75);
}
[data-testid="stFormSubmitButton"] > button[kind="primaryFormSubmit"]:hover,
.stButton > button[kind="primary"]:hover {
    background: var(--indigo-deep);
    color: #fff;
    transform: translateY(-3px);
    box-shadow: 0 20px 32px -8px rgba(59,53,144,0.85);
}

/* Sidebar history: white task cards */
[data-testid="stSidebar"] .stButton > button {
    justify-content: flex-start;
    text-align: left;
    background: #fff;
    color: var(--indigo-deep);
    border-radius: 18px;
    font-weight: 600;
    box-shadow: var(--shadow);
    animation: ara-slide .45s var(--ease) both;
}
[data-testid="stSidebar"] .stButton > button:hover { background: #fff; color: var(--indigo); transform: translateX(4px) translateY(-2px); box-shadow: var(--shadow-hover); }

/* Inputs: white pills */
div[data-baseweb="input"],
div[data-baseweb="base-input"],
div[data-baseweb="select"] > div {
    background: #fff !important;
    border-radius: 999px !important;
    border: 1px solid #DCE1F2 !important;
    box-shadow: var(--shadow);
    transition: box-shadow .25s var(--ease), border-color .2s ease, transform .25s var(--ease);
}
div[data-baseweb="input"]:hover,
div[data-baseweb="select"] > div:hover { box-shadow: var(--shadow-hover); transform: translateY(-1px); }
div[data-baseweb="input"]:focus-within,
div[data-baseweb="select"] > div:focus-within {
    border-color: var(--indigo) !important;
    box-shadow: 0 0 0 4px rgba(59,53,144,0.18), var(--shadow-hover);
}
div[data-baseweb="input"] input { padding-left: 1.1rem; }

/* Cards */
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stMarkdownContainer"]),
[data-testid="stExpander"],
[data-testid="stAlert"] {
    background: var(--card);
    border: none;
    border-radius: 22px;
    box-shadow: var(--shadow);
    animation: ara-rise .55s var(--ease) both;
    transition: transform .3s var(--ease), box-shadow .3s var(--ease);
}
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stMarkdownContainer"]):hover,
[data-testid="stExpander"]:hover {
    transform: translateY(-3px);
    box-shadow: var(--shadow-hover);
}
[data-testid="stExpander"] details { border: none; }
[data-testid="stExpander"] summary { border-radius: 22px; font-weight: 600; }
[data-baseweb="popover"] > div { border-radius: 18px !important; box-shadow: var(--shadow); }
hr { border-color: #DCE1F2 !important; }

/* Pipeline rows (task-list style) */
.ara-step {
    display: flex; align-items: center; gap: 12px;
    background: #fff; border-radius: 18px;
    padding: 10px 12px; margin-bottom: 12px;
    box-shadow: var(--shadow);
    animation: ara-slide .5s var(--ease) both;
    transition: transform .3s var(--ease), box-shadow .3s var(--ease);
}
.ara-step:nth-of-type(2) { animation-delay: .06s; }
.ara-step:hover { transform: translateX(5px) translateY(-2px); box-shadow: var(--shadow-hover); }
.ara-step:hover .ara-step-icon { transform: rotate(-8deg) scale(1.08); }
.ara-step-icon {
    flex: 0 0 38px; height: 38px; border-radius: 12px;
    background: var(--indigo); color: #fff;
    display: grid; place-items: center; font-weight: 700; font-size: .9rem;
    transition: transform .3s var(--ease);
}
.ara-step-name { font-weight: 650; font-size: .92rem; color: #1D1B3B; line-height: 1.2; }
.ara-step-desc { font-size: .76rem; color: var(--muted); }

/* Topic chip shown above the report */
.ara-chip {
    display: inline-block; background: var(--chip); color: var(--indigo);
    border-radius: 999px; padding: 4px 14px; font-size: .8rem; font-weight: 600;
    margin-bottom: 10px; box-shadow: 0 6px 14px -8px rgba(46,42,120,0.5);
    animation: ara-rise .45s var(--ease) both;
}

/* Agent activity log */
.ara-log {
    background: #F6F7FC;
    border-radius: 18px;
    box-shadow: inset 0 2px 8px rgba(46,42,120,0.10);
    padding: 14px 18px;
    max-height: 360px;
    overflow-y: auto;
    font-family: "Source Code Pro", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    font-size: 0.8125rem;
    line-height: 1.6;
    color: #1D1B3B;
}
.ara-log-line { padding: 4px 0; animation: ara-rise .35s var(--ease) both; }
.ara-log-line + .ara-log-line { border-top: 1px solid #E3E7F5; }
.ara-log-line.is-tool { padding-left: 20px; color: #6A6F8C; }
.ara-log-line.is-thought { padding-left: 20px; color: #4A4770; font-style: italic; white-space: pre-wrap;
    background: #ECEFFB; border-left: 3px solid var(--indigo); border-radius: 8px; margin: 4px 0; padding-right: 10px; }
.ara-log-line.is-thought::before { content: "💭 Thinking: "; font-style: normal; font-weight: 700; color: var(--indigo); }
.ara-log-line.is-done { color: var(--indigo); font-weight: 700; }


/* ── Polish ── */
::selection { background: rgba(59,53,144,0.22); }
* { scrollbar-width: thin; scrollbar-color: #B9C0E3 transparent; }
[data-testid="stAppDeployButton"], #MainMenu, footer { display: none !important; }

.ara-brand { display: flex; align-items: center; gap: 12px; margin: 4px 0 18px; }
.ara-logo {
    width: 42px; height: 42px; border-radius: 14px; color: #fff; font-weight: 800;
    display: grid; place-items: center; font-size: 1.05rem;
    background: linear-gradient(135deg, #5A52C9, #2E2A78);
    box-shadow: 0 10px 20px -8px rgba(59,53,144,0.8);
}
.ara-brand b { display: block; font-size: 1rem; color: #1D1B3B; line-height: 1.15; }
.ara-brand span { font-size: .75rem; color: var(--muted); }

.ara-pills { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 16px; position: relative; }
.ara-pills span {
    background: rgba(255,255,255,0.14); border: 1px solid rgba(255,255,255,0.22);
    border-radius: 999px; padding: 4px 12px; font-size: .75rem; font-weight: 600;
    backdrop-filter: blur(6px);
}

.ara-label { font-size: .75rem; font-weight: 700; letter-spacing: .08em; text-transform: uppercase;
    color: var(--muted); margin: 22px 0 10px; }

/* Suggestion cards (main area buttons inside .ara-suggest) */
[data-testid="stElementContainer"]:has(.ara-suggest) + [data-testid="stHorizontalBlock"] .stButton > button {
    background: #fff; color: var(--indigo-deep); text-align: left; justify-content: flex-start;
    border-radius: 20px; padding: 16px 18px; min-height: 84px; font-weight: 650; line-height: 1.35;
    box-shadow: var(--shadow); animation: ara-rise .5s var(--ease) both;
}
[data-testid="stElementContainer"]:has(.ara-suggest) + [data-testid="stHorizontalBlock"] .stButton > button:hover {
    background: #fff; transform: translateY(-4px); box-shadow: var(--shadow-hover);
}

/* Live stepper */
.ara-stepper { display: flex; align-items: center; background: #fff; border-radius: 22px;
    padding: 18px 22px; box-shadow: var(--shadow); margin: 8px 0 14px; animation: ara-rise .4s var(--ease) both; }
.ara-node { display: flex; flex-direction: column; align-items: center; gap: 6px; flex: 0 0 auto; min-width: 74px; }
.ara-dot { width: 36px; height: 36px; border-radius: 50%; display: grid; place-items: center;
    background: var(--chip); color: var(--indigo); font-weight: 700; font-size: .85rem;
    transition: all .4s var(--ease); }
.ara-node small { font-size: .72rem; color: var(--muted); font-weight: 600; }
.ara-node.is-active .ara-dot { background: var(--indigo); color: #fff; animation: ara-pulse 1.6s ease-out infinite; }
.ara-node.is-active small { color: var(--indigo); }
.ara-node.is-done .ara-dot { background: #2FA97C; color: #fff; }
.ara-line { flex: 1; height: 4px; border-radius: 4px; background: var(--chip); margin: 0 4px 22px; overflow: hidden; }
.ara-line i { display: block; height: 100%; width: 0; background: #2FA97C; transition: width .6s var(--ease); }
.ara-line.is-done i { width: 100%; }
.ara-line.is-active i { width: 50%; background: var(--indigo); }
@keyframes ara-pulse { 0% { box-shadow: 0 0 0 0 rgba(59,53,144,0.45); } 100% { box-shadow: 0 0 0 14px rgba(59,53,144,0); } }

.ara-status { display: inline-flex; align-items: center; gap: 8px; background: var(--chip); color: var(--indigo);
    border-radius: 999px; padding: 6px 16px; font-weight: 650; font-size: .88rem; }
.ara-status::before { content: ""; width: 8px; height: 8px; border-radius: 50%; background: var(--indigo);
    animation: ara-pulse 1.4s ease-out infinite; }

/* Stat tiles */
.ara-stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; margin: 14px 0 18px; }
.ara-stat { background: #fff; border-radius: 20px; padding: 14px 18px; box-shadow: var(--shadow);
    animation: ara-rise .5s var(--ease) both; transition: transform .3s var(--ease), box-shadow .3s var(--ease); }
.ara-stat:hover { transform: translateY(-3px); box-shadow: var(--shadow-hover); }
.ara-stat b { display: block; font-size: 1.4rem; color: var(--indigo); line-height: 1.1; }
.ara-stat span { font-size: .75rem; color: var(--muted); font-weight: 600; }

/* Report typography */
[data-testid="stVerticalBlockBorderWrapper"] h1, [data-testid="stVerticalBlockBorderWrapper"] h2,
[data-testid="stVerticalBlockBorderWrapper"] h3 { color: var(--indigo-deep); }
[data-testid="stVerticalBlockBorderWrapper"] h2 { border-left: 4px solid var(--indigo); padding-left: 12px; margin-top: 1.4rem; }
[data-testid="stVerticalBlockBorderWrapper"] a { color: var(--indigo); text-decoration-color: rgba(59,53,144,.35); }
[data-testid="stVerticalBlockBorderWrapper"] blockquote { border-left: 4px solid var(--chip); background: #F6F7FC;
    border-radius: 0 14px 14px 0; padding: 8px 16px; }
[data-testid="stVerticalBlockBorderWrapper"] code { background: var(--chip); color: var(--indigo-deep); border-radius: 6px; padding: 1px 6px; }
[data-testid="stVerticalBlockBorderWrapper"] table { border-radius: 14px; overflow: hidden; }
[data-testid="stVerticalBlockBorderWrapper"] th { background: var(--chip); color: var(--indigo-deep); }

/* Sidebar toggle (collapse + expand) */
[data-testid="stSidebarCollapseButton"] button,
[data-testid="stExpandSidebarButton"],
[data-testid="stExpandSidebarButton"] button,
[data-testid="collapsedControl"] button {
    visibility: visible !important; opacity: 1 !important;
    background: #fff !important; color: var(--indigo) !important;
    border-radius: 50% !important; width: 38px; height: 38px;
    box-shadow: var(--shadow); transition: transform .25s var(--ease), box-shadow .25s var(--ease);
}
[data-testid="stSidebarCollapseButton"] button:hover,
[data-testid="stExpandSidebarButton"]:hover,
[data-testid="collapsedControl"] button:hover {
    transform: scale(1.1); box-shadow: var(--shadow-hover);
}
[data-testid="stSidebarCollapseButton"] svg, [data-testid="stExpandSidebarButton"] svg { color: var(--indigo); }

/* Sidebar section headers */
.ara-sec { display: flex; align-items: center; justify-content: space-between;
    font-size: .72rem; font-weight: 800; letter-spacing: .1em; text-transform: uppercase;
    color: var(--indigo-deep); margin: 20px 0 12px; }
.ara-sec em { font-style: normal; background: var(--indigo); color: #fff; border-radius: 999px;
    min-width: 22px; padding: 1px 8px; text-align: center; letter-spacing: 0; font-size: .72rem; }
.ara-empty { background: rgba(255,255,255,0.6); border: 1.5px dashed #BFC7E6; border-radius: 18px;
    padding: 16px; text-align: center; color: var(--muted); font-size: .82rem; line-height: 1.5; }

/* Pipeline: timeline of cards */
.ara-pipeline { position: relative; display: flex; flex-direction: column; gap: 10px; }
.ara-pipeline::before { content: ""; position: absolute; left: 33px; top: 30px; bottom: 30px; width: 2px;
    background: repeating-linear-gradient(to bottom, #B9C0E3 0 5px, transparent 5px 10px); }
.ara-pstep { position: relative; display: flex; align-items: center; gap: 12px; background: #fff;
    border-radius: 18px; padding: 11px 14px 11px 12px; box-shadow: var(--shadow);
    animation: ara-slide .5s var(--ease) both;
    transition: transform .3s var(--ease), box-shadow .3s var(--ease); }
.ara-pstep:nth-child(2) { animation-delay: .06s; } .ara-pstep:nth-child(3) { animation-delay: .12s; }
.ara-pstep:nth-child(4) { animation-delay: .18s; }
.ara-pstep:hover { transform: translateX(5px) translateY(-2px); box-shadow: var(--shadow-hover); }
.ara-pico { flex: 0 0 42px; height: 42px; border-radius: 14px; display: grid; place-items: center; color: #fff;
    background: linear-gradient(135deg, #5A52C9, #2E2A78); box-shadow: 0 8px 16px -8px rgba(59,53,144,.8);
    transition: transform .3s var(--ease); }
.ara-pico svg { width: 21px; height: 21px; }
.ara-pstep:hover .ara-pico { transform: rotate(-8deg) scale(1.08); }
.ara-ptxt { flex: 1; min-width: 0; }
.ara-pnum { flex: 0 0 auto; width: 22px; height: 22px; border-radius: 50%; background: var(--chip); color: var(--indigo);
    font-size: .72rem; font-weight: 800; display: grid; place-items: center; }

/* Chat input + edit thread */
.block-container { padding-bottom: 8rem; }
[data-testid="stBottom"] > div, [data-testid="stBottomBlockContainer"] { background: transparent !important; }
[data-testid="stBottom"]::before { content: ""; position: absolute; inset: -30px 0 0 0; pointer-events: none;
    background: linear-gradient(to bottom, rgba(225,229,243,0), #E1E5F3 70%); }
[data-testid="stChatInput"] { position: relative; background: #fff !important; border: 1px solid #DCE1F2 !important;
    border-radius: 999px !important; box-shadow: 0 -2px 6px rgba(46,42,120,0.05), 0 18px 40px -12px rgba(46,42,120,0.45);
    padding: 4px 6px 4px 14px; transition: box-shadow .25s var(--ease), transform .25s var(--ease); }
[data-testid="stChatInput"]:focus-within { box-shadow: 0 0 0 4px rgba(59,53,144,0.18), 0 22px 44px -12px rgba(46,42,120,0.55);
    transform: translateY(-2px); }
[data-testid="stChatInput"] textarea { color: #1D1B3B !important; -webkit-text-fill-color: #1D1B3B !important; caret-color: var(--indigo); }
[data-testid="stChatInput"] textarea::placeholder { color: #6A6F8C !important; -webkit-text-fill-color: #6A6F8C !important; opacity: 1; }
[data-testid="stTextInput"] input, [data-testid="stTextArea"] textarea, [data-baseweb="select"] > div { background: #fff !important; color: #1D1B3B !important; -webkit-text-fill-color: #1D1B3B !important; }
[data-testid="stTextInput"] input::placeholder, [data-testid="stTextArea"] textarea::placeholder { color: #6A6F8C !important; -webkit-text-fill-color: #6A6F8C !important; opacity: 1; }
[data-baseweb="popover"] li, [data-baseweb="menu"] li { color: #1D1B3B !important; background: #fff !important; }
[data-testid="stExpander"] summary, [data-testid="stExpander"] summary * { color: #1D1B3B !important; }
[data-testid="stExpander"] details { background: #fff; border-radius: 14px; }
[data-testid="stMain"] label, [data-testid="stSidebar"] label, [data-testid="stCaptionContainer"], .stSubheader, h1, h2, h3 { color: var(--indigo-deep); }
[data-testid="stChatInput"] > div, [data-testid="stChatInput"] textarea { background: transparent !important; border: none !important; box-shadow: none !important; }
[data-testid="stChatInputSubmitButton"] { background: var(--indigo) !important; color: #fff !important; border-radius: 50% !important;
    box-shadow: 0 8px 16px -6px rgba(59,53,144,.8); transition: transform .25s var(--ease); }
[data-testid="stChatInputSubmitButton"]:hover { transform: scale(1.1) rotate(-8deg); }
[data-testid="stChatInputSubmitButton"]:disabled { background: var(--chip) !important; box-shadow: none; }
[data-testid="stChatMessage"] { background: #fff; border-radius: 20px; padding: 14px 18px; margin-bottom: 10px;
    box-shadow: var(--shadow); animation: ara-rise .4s var(--ease) both; }
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) { background: var(--indigo); color: #fff; }
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) * { color: #fff; }
[data-testid="stChatMessageAvatarUser"] { background: rgba(255,255,255,.2); }
[data-testid="stChatMessageAvatarAssistant"] { background: var(--indigo); color: #fff; }
[data-testid="stStatusWidget"], [data-testid="stStatus"] { border-radius: 16px; }

@media (prefers-reduced-motion: reduce) {
    *, *::before, *::after { animation: none !important; transition: none !important; }
}
</style>
"""


def _format_message(text: str) -> str:
    """Escape agent text for HTML and render **bold** spans."""
    escaped = html.escape(text)
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)


def _log_line(etype: str, msg: str) -> str:
    if etype == "tool_call":
        css = "ara-log-line is-tool"
    elif etype == "thought":
        css = "ara-log-line is-thought"
    elif etype in ("complete", "node_done"):
        css = "ara-log-line is-done"
    else:
        css = "ara-log-line"
    return f'<div class="{css}">{_format_message(msg)}</div>'


# ── Saved chats ────────────────────────────────────────────────────────────────
# Every finished research (with its edit thread and undo versions) is kept in a
# JSON file so chats survive a page refresh or app restart. API keys are never
# stored here.
SESSIONS_FILE = Path(__file__).parent / "sessions" / "history.json"
MAX_SESSIONS = 50


def _load_sessions() -> list:
    try:
        data = json.loads(SESSIONS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    return [d for d in data if isinstance(d, dict) and d.get("topic") and d.get("report")][-MAX_SESSIONS:]


def _save_sessions(history: list) -> None:
    try:
        SESSIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = SESSIONS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(history[-MAX_SESSIONS:], ensure_ascii=False), encoding="utf-8")
        tmp.replace(SESSIONS_FILE)
    except OSError:
        pass  # saving is best effort; the app keeps working from memory


def _reset_chat() -> None:
    """Start a fresh chat. Saved chats stay in the sidebar."""
    for k in ("report", "error", "topic", "pending_edit"):
        st.session_state[k] = ""
    st.session_state.log = []
    st.session_state.chat = []
    st.session_state.versions = []
    st.session_state.viewing_idx = None
    st.session_state.report_rev += 1


PIPELINE_NODES = [("researcher", "Research"), ("rag_builder", "Index"), ("reporter", "Report")]


def _stepper_html(done: set, active: str | None) -> str:
    parts = []
    for i, (key, label) in enumerate(PIPELINE_NODES):
        state = "is-done" if key in done else ("is-active" if key == active else "")
        mark = "✓" if key in done else str(i + 1)
        parts.append(f'<div class="ara-node {state}"><div class="ara-dot">{mark}</div><small>{label}</small></div>')
        if i < len(PIPELINE_NODES) - 1:
            nxt = PIPELINE_NODES[i + 1][0]
            line = "is-done" if key in done else ("is-active" if key == active else "")
            if key in done and nxt == active:
                line = "is-done"
            parts.append(f'<div class="ara-line {line}"><i></i></div>')
    return f'<div class="ara-stepper">{"".join(parts)}</div>'


SUGGESTIONS = [
    "LangGraph multi-agent systems",
    "RAG vs fine-tuning in 2026",
    "Latest advances in AI agents",
]


def streamlit_app():
    import queue
    import threading
    from datetime import datetime

    st.set_page_config(
        page_title="AI Research Assistant",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    st.markdown(APP_CSS, unsafe_allow_html=True)

    # ── Session state init ─────────────────────────────────────────────────────
    defaults = {
        "topic": "",
        "report": "",
        "error": "",
        "running": False,
        "log": [],
        "history": None,        # filled from disk below: list of {topic, report, log, ts, chat, versions}
        "viewing_idx": None,    # index into history for sidebar click
        "run_config": None,     # LLMConfig for the active run (holds the key; memory only)
        "chat": [],             # edit thread for the current report: {role, text}
        "versions": [],         # earlier versions of the current report, for undo
        "report_rev": 0,        # bumps whenever the report text changes (resets the manual editor)
        "pending_edit": "",     # edit instruction waiting to be processed
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v
    if st.session_state.history is None:
        st.session_state.history = _load_sessions()

    # ── Sidebar ────────────────────────────────────────────────────────────────
    running = st.session_state.running
    try:
        env_cfg = env_config()
    except ValueError as exc:
        env_cfg = None
        st.sidebar.error(str(exc))

    ICONS = {
        "Supervisor": '<path d="M6 3v6a4 4 0 0 0 4 4h4a4 4 0 0 1 4 4v4"/><circle cx="6" cy="3" r="1.5"/><path d="m15 19 3 3 3-3"/>',
        "Researcher": '<circle cx="11" cy="11" r="6.5"/><path d="m20 20-4.2-4.2"/>',
        "RAG builder": '<ellipse cx="12" cy="5.5" rx="7" ry="2.8"/><path d="M5 5.5v6c0 1.6 3.1 2.8 7 2.8s7-1.2 7-2.8v-6M5 11.5v6c0 1.6 3.1 2.8 7 2.8s7-1.2 7-2.8v-6"/>',
        "Reporter": '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h4"/>',
    }

    with st.sidebar:
        st.markdown(
            '<div class="ara-brand"><div class="ara-logo">AR</div>'
            "<div><b>Research Assistant</b><span>Agents · RAG · MCP</span></div></div>",
            unsafe_allow_html=True,
        )
        # Containers fix the visual order (model, chats, pipeline) while the
        # model widgets still run before the main area needs their values.
        model_box = st.container()
        hist_box = st.container()
        pipe_box = st.container()

    # ── Chats ──────────────────────────────────────────────────────────────────
    with hist_box:
        count = len(st.session_state.history)
        st.markdown(
            f'<div class="ara-sec"><span>Chats</span>'
            f'{f"<em>{count}</em>" if count else ""}</div>',
            unsafe_allow_html=True,
        )
        if st.button("＋  New chat", key="new_chat", type="primary", width="stretch",
                     disabled=running):
            _reset_chat()
            st.rerun()

        if not count:
            st.markdown('<div class="ara-empty">No saved chats yet.<br>Every research you run is saved here.</div>',
                        unsafe_allow_html=True)
        else:
            active = st.session_state.viewing_idx
            if active is not None:
                st.markdown(
                    f"<style>.st-key-hist_{active} button "
                    "{ background: #E7E9FA !important; box-shadow: inset 4px 0 0 #3B3590, var(--shadow) !important; }"
                    "</style>",
                    unsafe_allow_html=True,
                )
            for i, item in enumerate(reversed(st.session_state.history)):
                real_idx = count - 1 - i
                truncated = item["topic"][:38] + "…" if len(item["topic"]) > 40 else item["topic"]
                label = f"{truncated}\n{item.get('ts', '')}"
                if st.button(label, key=f"hist_{real_idx}", width="stretch", disabled=running):
                    st.session_state.viewing_idx = real_idx
                    st.session_state.topic = item["topic"]
                    st.session_state.report = item["report"]
                    st.session_state.log = item.get("log", [])
                    st.session_state.chat = list(item.get("chat", []))
                    st.session_state.versions = list(item.get("versions", []))
                    st.session_state.elapsed = item.get("elapsed")
                    st.session_state.pending_edit = ""
                    st.session_state.report_rev += 1
                    st.session_state.error = ""
                    st.rerun()
            if st.button("Delete all chats", key="clear_hist", width="stretch", disabled=running):
                st.session_state.history = []
                _save_sessions([])
                _reset_chat()
                st.rerun()

    # ── Pipeline ───────────────────────────────────────────────────────────────
    with pipe_box:
        st.markdown('<div class="ara-sec"><span>Pipeline</span></div>', unsafe_allow_html=True)
        steps = [
            ("Supervisor", "Routes workflow phases"),
            ("Researcher", "Web, ArXiv, Wikipedia"),
            ("RAG builder", "ChromaDB indexing"),
            ("Reporter", "Writes the final report"),
        ]
        cards = []
        for n, (name, desc) in enumerate(steps, 1):
            cards.append(
                '<div class="ara-pstep">'
                f'<div class="ara-pico"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
                f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</svg></div>'
                f'<div class="ara-ptxt"><div class="ara-step-name">{name}</div>'
                f'<div class="ara-step-desc">{desc}</div></div>'
                f'<div class="ara-pnum">{n}</div></div>'
            )
        st.markdown(f'<div class="ara-pipeline">{"".join(cards)}</div>', unsafe_allow_html=True)

    # ── Model settings ─────────────────────────────────────────────────────────
    with model_box:
        st.markdown('<div class="ara-sec"><span>Model</span></div>', unsafe_allow_html=True)
        provider_ids = list(PROVIDERS)
        default_provider = env_cfg.provider if env_cfg else provider_ids[0]
        provider = st.selectbox(
            "Provider",
            provider_ids,
            index=provider_ids.index(default_provider),
            format_func=lambda p: PROVIDERS[p].label,
            key="provider",
            disabled=running,
        )
        spec = PROVIDERS[provider]
        default_model = env_cfg.model if (env_cfg and env_cfg.provider == provider) else spec.default_model
        model = st.text_input(
            "Model ID",
            value=default_model,
            key=f"model_{provider}",
            disabled=running,
        )
        ui_key = st.text_input(
            "API key",
            type="password",
            key=f"apikey_{provider}",
            placeholder="Paste a key to use it for this session",
            disabled=running,
        )
        if ui_key.strip():
            st.caption("Using the key you entered. It is kept in this browser session only.")
        elif env_key_for(provider):
            st.caption("Using the key from .env.")
        else:
            st.caption(f"No key yet. Enter a {spec.label} key, or set {spec.key_envs[0]} in .env.")
        if provider == "anthropic":
            st.caption("Anthropic has no embeddings API, so RAG uses a local embedding model.")
        st.caption("LangGraph, LangChain, ChromaDB, Tavily, ArXiv")

    # ── Main content ───────────────────────────────────────────────────────────
    st.markdown(
        '<div class="ara-hero"><small>LangGraph · RAG · MCP</small>'
        "<h1>AI Research Assistant</h1>"
        "<p>Type a topic in the chat box below to generate a report, then keep chatting to edit it.</p>"
        '<div class="ara-pills"><span>Web + ArXiv</span><span>ChromaDB RAG</span><span>Structured report</span></div></div>',
        unsafe_allow_html=True,
    )

    # ── Chat input (pinned to the bottom of the page) ──────────────────────────
    # No report yet: the message is a research topic. With a report: it is an edit instruction.
    has_report = bool(st.session_state.report)
    prompt = st.chat_input(
        "Ask for changes: remove a section, add details, or paste links to update from…"
        if has_report
        else "Research topic, e.g. LangGraph multi-agent systems",
        disabled=st.session_state.running or bool(st.session_state.pending_edit),
    )
    start_clicked = False
    topic_input = ""
    if prompt and prompt.strip():
        if has_report:
            st.session_state.pending_edit = prompt.strip()
        else:
            st.session_state.topic = prompt.strip()
            st.session_state.autostart = True
        st.rerun()

    # ── Suggestions (empty state) ──────────────────────────────────────────────
    if not st.session_state.report and not st.session_state.running and not st.session_state.error:
        st.markdown('<div class="ara-label ara-suggest">Try one of these</div>', unsafe_allow_html=True)
        cols = st.columns(len(SUGGESTIONS))
        for col, text in zip(cols, SUGGESTIONS):
            with col:
                if st.button(text, key=f"sugg_{text}", width="stretch"):
                    st.session_state.topic = text
                    st.session_state.autostart = True
                    st.rerun()

    if st.session_state.pop("autostart", False):
        start_clicked = True
        topic_input = st.session_state.topic

    # ── Trigger ────────────────────────────────────────────────────────────────
    if start_clicked:
        run_cfg = make_config(provider, model, ui_key)
        if not topic_input.strip():
            st.error("Please enter a research topic.")
        elif not run_cfg.is_ready:
            st.error(
                f"No API key for {spec.label}. Enter one in the sidebar, "
                f"or set {spec.key_envs[0]} in .env."
            )
        else:
            st.session_state.run_config = run_cfg
            st.session_state.topic = topic_input.strip()
            st.session_state.report = ""
            st.session_state.error = ""
            st.session_state.log = []
            st.session_state.chat = []
            st.session_state.versions = []
            st.session_state.report_rev += 1
            st.session_state.running = True
            st.session_state.viewing_idx = None
            st.rerun()

    # ── Live research panel ────────────────────────────────────────────────────
    if st.session_state.running:
        st.markdown(
            f'<span class="ara-status">Researching: {html.escape(st.session_state.topic)}</span>',
            unsafe_allow_html=True,
        )
        stepper_placeholder = st.empty()
        stepper_placeholder.markdown(_stepper_html(set(), "researcher"), unsafe_allow_html=True)

        st.subheader("Agent activity")
        log_placeholder = st.empty()
        started_at = time.time()
        done_nodes: set = set()
        active_node = "researcher"

        event_queue: queue.Queue = queue.Queue()
        result_holder: dict = {}

        def _callback(event: dict) -> None:
            event_queue.put(event)

        topic_snapshot = st.session_state.topic
        run_cfg_snapshot = st.session_state.run_config

        def _worker() -> None:
            try:
                final_state = run_research(
                    topic_snapshot,
                    status_callback=_callback,
                    llm_config=run_cfg_snapshot,
                )
                result_holder["state"] = final_state
            except Exception as exc:
                log.error("ui run failed: %s", safe_error(exc))
                result_holder["error"] = redact(str(exc))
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
            node = event.get("node")
            if node in dict(PIPELINE_NODES):
                if etype == "node_start":
                    active_node = node
                elif etype == "node_done":
                    done_nodes.add(node)
                    active_node = None
                stepper_placeholder.markdown(_stepper_html(done_nodes, active_node), unsafe_allow_html=True)
            log_lines.append(_log_line(etype, msg))
            log_placeholder.markdown(
                f'<div class="ara-log">{"".join(log_lines)}</div>',
                unsafe_allow_html=True,
            )

        thread.join()

        # Store results
        st.session_state.running = False
        st.session_state.log = log_lines
        st.session_state.elapsed = time.time() - started_at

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
                "chat": [],
                "versions": [],
                "elapsed": st.session_state.get("elapsed"),
            })
            st.session_state.history = st.session_state.history[-MAX_SESSIONS:]
            st.session_state.viewing_idx = len(st.session_state.history) - 1
            _save_sessions(st.session_state.history)

        st.rerun()

    # ── Show activity log (post-run) ───────────────────────────────────────────
    if st.session_state.log and not st.session_state.running:
        with st.expander("Agent activity log", expanded=False):
            st.markdown(
                f'<div class="ara-log">{"".join(st.session_state.log)}</div>',
                unsafe_allow_html=True,
            )

    # ── Error ──────────────────────────────────────────────────────────────────
    if st.session_state.error:
        st.error(st.session_state.error)

    # ── Report ─────────────────────────────────────────────────────────────────
    def _sync_history() -> None:
        """Keep the saved history entry in step with the report being edited."""
        i = st.session_state.viewing_idx
        if i is not None and 0 <= i < len(st.session_state.history):
            st.session_state.history[i].update(
                report=st.session_state.report,
                chat=list(st.session_state.chat),
                versions=list(st.session_state.versions),
            )
            _save_sessions(st.session_state.history)

    def _commit(new_report: str) -> None:
        st.session_state.versions = (st.session_state.versions + [st.session_state.report])[-20:]
        st.session_state.report = new_report
        st.session_state.report_rev += 1

    if st.session_state.report:
        st.divider()
        head_col, new_col = st.columns([4, 1], vertical_alignment="center")
        with head_col:
            st.header("Research report")
        with new_col:
            if st.button("New chat", key="new_research", width="stretch"):
                _reset_chat()
                st.rerun()
        st.markdown(
            f'<span class="ara-chip">{html.escape(st.session_state.topic)}</span>',
            unsafe_allow_html=True,
        )
        words = len(st.session_state.report.split())
        elapsed = st.session_state.get("elapsed")
        tiles = [(f"{words:,}", "Words"), (f"{max(1, round(words / 220))} min", "Read time")]
        tiles.append((f"{elapsed:.0f}s" if elapsed else "–", "Research time"))
        st.markdown(
            '<div class="ara-stats">'
            + "".join(f'<div class="ara-stat"><b>{v}</b><span>{k}</span></div>' for v, k in tiles)
            + "</div>",
            unsafe_allow_html=True,
        )
        with st.container(border=True):
            st.markdown(st.session_state.report)

        act_dl, act_undo, _spacer = st.columns([1.3, 1.3, 2.4])
        with act_dl:
            st.download_button(
                label="Download report (.md)",
                data=st.session_state.report,
                file_name=f"report_{st.session_state.topic[:40].replace(' ', '_')}.md",
                mime="text/markdown",
                width="stretch",
            )
        with act_undo:
            if st.button("Undo last change", key="undo_edit", width="stretch",
                         disabled=not st.session_state.versions):
                st.session_state.report = st.session_state.versions.pop()
                st.session_state.report_rev += 1
                st.session_state.chat.append({"role": "assistant", "text": "Reverted to the previous version."})
                _sync_history()
                st.rerun()

        with st.expander("Edit manually"):
            draft = st.text_area(
                "Report Markdown",
                value=st.session_state.report,
                height=360,
                key=f"manual_{st.session_state.report_rev}",
                label_visibility="collapsed",
            )
            if st.button("Save my edits", key="save_manual", type="primary",
                         disabled=draft.strip() == st.session_state.report.strip() or not draft.strip()):
                _commit(draft.strip())
                st.session_state.chat.append({"role": "assistant", "text": "Saved your manual edits."})
                _sync_history()
                st.rerun()

        # ── Edit conversation ──────────────────────────────────────────────────
        st.markdown('<div class="ara-label">Edit this report</div>', unsafe_allow_html=True)
        if not st.session_state.chat and not st.session_state.pending_edit:
            st.markdown(
                '<div class="ara-empty">Use the chat box below to change the report. For example:<br>'
                "<b>Remove the Future Outlook section</b><br>"
                "<b>Add details from https://… to Key Findings</b><br>"
                "<b>Make the summary shorter</b></div>",
                unsafe_allow_html=True,
            )
        for m in st.session_state.chat:
            with st.chat_message(m["role"]):
                st.markdown(m["text"])

        if st.session_state.pending_edit:
            instruction = st.session_state.pending_edit
            st.session_state.pending_edit = ""
            with st.chat_message("user"):
                st.markdown(instruction)
            with st.chat_message("assistant"):
                edit_cfg = make_config(provider, model, ui_key)
                if not edit_cfg.is_ready:
                    reply = (f"No API key for {spec.label}. Enter one in the sidebar, "
                             f"or set {spec.key_envs[0]} in .env.")
                    st.markdown(reply)
                else:
                    with st.status("Updating the report…", expanded=True) as status_box:
                        try:
                            result = edit_report(
                                st.session_state.report, instruction, edit_cfg,
                                status=lambda msg: status_box.write(msg),
                            )
                            _commit(result["report"])
                            reply = result["summary"]
                            if result["links"]:
                                reply += "\n\n" + "\n".join(
                                    f"- {'✅ Read' if ok else '⚠️ Could not read'} {url}"
                                    for url, ok in result["links"]
                                )
                            status_box.update(label="Report updated", state="complete", expanded=False)
                        except Exception as exc:
                            log.error("ui edit failed: %s", safe_error(exc))
                            reply = f"Could not update the report: {redact(str(exc))}"
                            status_box.update(label="Update failed", state="error", expanded=False)
            st.session_state.chat += [
                {"role": "user", "text": instruction},
                {"role": "assistant", "text": reply},
            ]
            _sync_history()
            st.rerun()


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
