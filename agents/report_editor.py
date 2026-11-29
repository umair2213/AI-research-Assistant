"""
agents/report_editor.py
────────────────────────
Follow-up editing of an already generated report.

The user types an instruction in the chat box, for example:
  - "Remove the Future Outlook section"
  - "Add this to Key Findings: https://example.com/post"
  - "Look at these links and update the report: <url1> <url2>"

Any http(s) links in the instruction are fetched with the same scraper the
research agents use, and the page text is handed to the LLM as source
material. The LLM changes only what was asked and returns the full report.
"""

from __future__ import annotations

import re
from typing import Callable, Optional

from langchain_core.messages import HumanMessage, SystemMessage

from config import settings
from config.llm import LLMConfig, build_chat_model, use_config

MAX_LINKS = 5
MAX_CHARS_PER_LINK = 6000

_URL_RE = re.compile(r"https?://[^\s<>\"'\)\]]+")

SYSTEM_PROMPT = """You are a careful editor of Markdown research reports.

You receive: the user's current report, an edit instruction, and optionally
source material fetched from links the user supplied.

Rules:
1. Apply ONLY what the instruction asks (remove, rewrite, shorten, add, restructure).
   Keep every other part of the report exactly as it is, in wording and order.
2. When you use source material, add its facts faithfully. Never invent facts.
   Add each used link to the References section (create it if missing).
3. If a link could not be fetched, do not guess its content. Say so in the summary.
4. Keep valid Markdown and the existing heading structure.
5. Write the summary in the same language and script the user used in the instruction.

Reply in exactly this format and nothing else:
<summary>1-3 short sentences saying what you changed</summary>
<report>
the full updated report in Markdown
</report>"""


def extract_urls(text: str) -> list[str]:
    """http(s) links in the text, de-duplicated, in order, without trailing punctuation."""
    seen: list[str] = []
    for raw in _URL_RE.findall(text):
        url = raw.rstrip(".,;:!?")
        if url not in seen:
            seen.append(url)
    return seen[:MAX_LINKS]


def _as_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):  # Anthropic content blocks
        return "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in content)
    return str(content)


def _parse(output: str) -> tuple[str, str]:
    summary_m = re.search(r"<summary>(.*?)</summary>", output, re.S)
    report_m = re.search(r"<report>\s*(.*?)\s*(?:</report>|$)", output, re.S)
    if not report_m or not report_m.group(1).strip():
        raise ValueError("The model did not return an updated report. Try rephrasing the instruction.")
    summary = summary_m.group(1).strip() if summary_m else "Report updated."
    return summary, report_m.group(1).strip()


def edit_report(
    report: str,
    instruction: str,
    llm_config: Optional[LLMConfig] = None,
    status: Optional[Callable[[str], None]] = None,
) -> dict:
    """
    Returns {"report": str, "summary": str, "links": [(url, ok), ...]}.
    Raises on LLM errors; the caller shows the message and keeps the old report.
    """
    say = status or (lambda _msg: None)

    sources: list[str] = []
    links: list[tuple[str, bool]] = []
    urls = extract_urls(instruction)
    if urls:
        from tools.custom_tools import WebScraperTool

        scraper = WebScraperTool()
        for url in urls:
            say(f"Reading {url}")
            text = scraper._run(url)
            ok = not text.startswith("[WebScraperTool ERROR]")
            links.append((url, ok))
            if ok:
                sources.append(f"### Source: {url}\n{text[:MAX_CHARS_PER_LINK]}")
            else:
                sources.append(f"### Source: {url}\n(Could not be fetched: {text})")

    say("Rewriting the report")
    parts = [f"## Current report\n{report}", f"## Instruction\n{instruction}"]
    if sources:
        parts.append("## Source material from the user's links\n" + "\n\n".join(sources))

    with use_config(llm_config):
        llm = build_chat_model(temperature=0.2, max_tokens=8192)
        response = settings.invoke_llm_with_retry(
            llm,
            [SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content="\n\n".join(parts))],
        )

    summary, updated = _parse(_as_text(response.content))
    return {"report": updated, "summary": summary, "links": links}
