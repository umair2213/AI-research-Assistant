"""
app/render.py
─────────────
Turning untrusted text (topics, model output, scraped links) into safe UI output.
"""

from __future__ import annotations

import html
import re


def no_images(text: str) -> str:
    """Markdown with images turned into ordinary links, so showing it fetches nothing.

    Every Markdown image starts with the two characters "![". An invisible joiner
    between them leaves a normal link. (st.markdown already shows raw HTML as text.)
    """
    text = re.sub(r"!\[\](?=[(\[])", "![image]", text)    # an empty label would be unclickable
    return re.sub(r"!(?=\[)", "!\u2060", text)


def plain(text: str) -> str:
    """Show text literally where Streamlit would read Markdown (button labels, alerts)."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|<>~$:])", r"\\\1", text)


def log_html(entries: list[dict]) -> str:
    """The activity log, for st.html (no Markdown processing). Entries: {type, message}."""
    css = {"tool_call": "is-tool", "thought": "is-thought", "complete": "is-done",
           "node_done": "is-done", "warning": "is-warning", "retry": "is-warning"}
    lines = []
    for entry in entries:
        text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html.escape(entry.get("message", "")))
        lines.append(f'<div class="ara-log-line {css.get(entry.get("type"), "")}">{text}</div>')
    # The inner div keeps normal order; the outer one is column-reverse in CSS,
    # which keeps the scroll box at the newest line.
    return f'<div class="ara-log"><div>{"".join(lines)}</div></div>'
