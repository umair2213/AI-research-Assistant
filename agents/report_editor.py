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
import threading
import time
from typing import Callable, Optional

from langchain_core.messages import HumanMessage, SystemMessage

from agents.sources import UNTRUSTED_RULE, find_urls, untrusted
from config import settings
from config.errors import RunCancelled, RunError
from config.llm import (LLMConfig, MissingKeyError, as_text, build_chat_model, clean_text,
                        current_config, use_config)
from config.logging_setup import get_logger, run_scope, safe_error
from config.runtime import Run, call_with_timeout, check, use_run

log = get_logger("editor")

MAX_LINKS = 5
MAX_CHARS_PER_LINK = 6000
_COMPLETE = {None, "stop", "end_turn", "stop_sequence"}


class EditError(RunError, ValueError):
    """The model's answer cannot be used; the old report is kept."""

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
</report>

""" + UNTRUSTED_RULE


def _all_urls(text: str) -> list[str]:
    return list(dict.fromkeys(find_urls(text)))


def extract_urls(text: str) -> list[str]:
    """The first MAX_LINKS http(s) links in the text, de-duplicated, without trailing punctuation."""
    return _all_urls(text)[:MAX_LINKS]


def _parse(output: str) -> tuple[str, str]:
    summary_m = re.search(r"<summary>(.*?)</summary>", output, re.S)
    # The closing tag is required: without it the report was cut off.
    report_m = re.search(r"<report>(.*)</report>", output, re.S)
    if not report_m or not report_m.group(1).strip():
        raise EditError("The model did not return a complete updated report, so nothing was changed. "
                        "Try rephrasing the instruction or asking for a smaller change.")
    summary = summary_m.group(1).strip() if summary_m else "Report updated."
    return summary, report_m.group(1).strip()


def edit_report(
    report: str,
    instruction: str,
    llm_config: Optional[LLMConfig] = None,
    status: Optional[Callable[[str], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> dict:
    """
    Returns {"report", "summary", "links": [(url, ok), ...], "skipped_links": [url, ...]}.
    Raises config.errors.RunError; the caller shows the message and keeps the old report.
    """
    say = status or (lambda _msg: None)

    def on_event(event: dict) -> None:
        say(event["message"])

    with run_scope(), use_config(llm_config), use_run(Run(settings.RUN_TIMEOUT, on_event, cancel_event)):
        started = time.perf_counter()
        try:
            result = _edit_report(report, instruction, say)
        except (RunError, MissingKeyError) as exc:
            log.error("edit failed after %.1fs: %s", time.perf_counter() - started, safe_error(exc))
            raise
        except Exception as exc:
            log.error("edit failed after %.1fs: %s", time.perf_counter() - started, safe_error(exc))
            raise RunError(f"The edit failed unexpectedly ({type(exc).__name__}). "
                           "See the log for details.") from exc
        log.info("edit complete in %.1fs links_ok=%d links_failed=%d report_chars=%d",
                 time.perf_counter() - started,
                 sum(1 for _, ok in result["links"] if ok),
                 sum(1 for _, ok in result["links"] if not ok),
                 len(result["report"]))
        return result


def _edit_report(report: str, instruction: str, say: Callable[[str], None]) -> dict:
    cfg = current_config()
    llm = build_chat_model(temperature=0.2, max_tokens=8192, timeout=settings.REPORT_TIMEOUT)

    sources: list[str] = []
    links: list[tuple[str, bool]] = []
    all_urls = _all_urls(instruction)
    urls, skipped = all_urls[:MAX_LINKS], all_urls[MAX_LINKS:]
    log.info("edit start instruction_chars=%d links=%d skipped=%d",
             len(instruction), len(urls), len(skipped))
    if urls:
        from tools.custom_tools import WebScraperTool

        scraper = WebScraperTool()
        for url in urls:
            check()
            say(f"Reading {url}")
            try:
                # the scraper logs a hashed reference, never the URL
                text = call_with_timeout(lambda u=url: scraper._run(u), 3 * settings.WEB_TIMEOUT)
            except RunCancelled:
                raise
            except Exception as exc:
                log.warning("edit link fetch failed: %s", safe_error(exc))
                text = "[WebScraperTool ERROR] Could not fetch the page."
            ok = not text.startswith("[WebScraperTool ERROR]")
            links.append((url, ok))
            body = untrusted(text[:MAX_CHARS_PER_LINK]) if ok else "(Could not be fetched.)"
            sources.append(f"### Source: {url}\n{body}")

    say("Rewriting the report")
    parts = [f"## Current report\n{report}", f"## Instruction\n{instruction}"]
    if sources:
        parts.append("## Source material from the user's links\n" + "\n\n".join(sources))

    log.info("edit llm provider=%s model=%s prompt_chars=%d",
             cfg.provider, cfg.model, sum(len(p) for p in parts))
    response = settings.invoke_llm_with_retry(
        llm,
        [SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content="\n\n".join(parts))],
        timeout=settings.REPORT_TIMEOUT,
    )

    output = clean_text(as_text(response.content))  # lone surrogates cannot be saved
    meta = getattr(response, "response_metadata", None) or {}
    reason = meta.get("finish_reason") or meta.get("stop_reason")
    try:
        if reason not in _COMPLETE:
            raise EditError("The model's answer was cut off before it finished, so nothing was "
                            "changed. Try asking for a smaller change.")
        summary, updated = _parse(output)
    except EditError:
        # Log the size only: the model output may contain report text.
        log.warning("edit output unusable output_chars=%d", len(output))
        raise
    return {"report": updated, "summary": summary, "links": links, "skipped_links": skipped}
