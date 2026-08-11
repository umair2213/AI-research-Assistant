"""
tools/custom_tools.py
──────────────────────
Custom LangChain tools used by the research agent:
  1. WebScraperTool   – fetches and cleans a webpage
  2. TextSummarizerTool – summarises arbitrary text via LLM
  3. SaveReportTool   – persists the final report to disk
"""

from __future__ import annotations

import os
from datetime import datetime
from typing import Type

import requests
from bs4 import BeautifulSoup
from langchain.tools import BaseTool
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from config import settings


# ── Input schemas ──────────────────────────────────────────────────────────────

class WebScraperInput(BaseModel):
    url: str = Field(description="Full URL of the webpage to scrape.")


class SummarizerInput(BaseModel):
    text: str = Field(description="Text content to summarise.")
    focus: str = Field(
        default="",
        description="Optional focus / angle for the summary.",
    )


class SaveReportInput(BaseModel):
    content: str = Field(description="Full markdown report content to save.")
    topic: str = Field(description="Research topic used to name the file.")


# ── Tool 1: Web Scraper ────────────────────────────────────────────────────────

class WebScraperTool(BaseTool):
    """
    Custom tool that fetches a URL, strips HTML noise, and returns clean text.
    Demonstrates: building a custom LangChain BaseTool with Pydantic validation.
    """

    name: str = "web_scraper"
    description: str = (
        "Fetches a web page from a URL and returns clean, readable text. "
        "Use this when you need the full content of a specific web page."
    )
    args_schema: Type[BaseModel] = WebScraperInput

    def _run(self, url: str) -> str:
        try:
            headers = {"User-Agent": "Mozilla/5.0 (AI Research Assistant Bot)"}
            response = requests.get(url, headers=headers, timeout=10)
            response.raise_for_status()

            soup = BeautifulSoup(response.text, "html.parser")

            # Remove scripts, styles, nav clutter
            for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
                tag.decompose()

            text = soup.get_text(separator="\n", strip=True)

            # Truncate to avoid token overflow
            return text[:8000] if len(text) > 8000 else text

        except Exception as exc:
            return f"[WebScraperTool ERROR] Could not fetch {url}: {exc}"

    async def _arun(self, url: str) -> str:
        return self._run(url)


# ── Tool 2: Text Summarizer ────────────────────────────────────────────────────

class TextSummarizerTool(BaseTool):
    """
    Custom tool that calls an LLM to produce a focused summary of any text.
    Demonstrates: nesting LLM calls inside a tool for specialised processing.
    """

    name: str = "text_summarizer"
    description: str = (
        "Summarises long text into concise bullet points. "
        "Optionally accepts a 'focus' to steer the summary."
    )
    args_schema: Type[BaseModel] = SummarizerInput

    def _run(self, text: str, focus: str = "") -> str:
        llm = ChatOpenAI(
            model=settings.LLM_MODEL,
            openai_api_key=settings.OPENAI_API_KEY,
            openai_api_base=settings.OPENAI_API_BASE,
            temperature=0,
        )
        focus_line = f" Focus specifically on: {focus}." if focus else ""
        prompt = (
            f"Summarise the following text into 5-7 clear bullet points.{focus_line}\n\n"
            f"TEXT:\n{text[:6000]}"
        )
        result = settings.invoke_llm_with_retry(llm, prompt)
        return result.content

    async def _arun(self, text: str, focus: str = "") -> str:
        return self._run(text, focus)


# ── Tool 3: Save Report ────────────────────────────────────────────────────────

class SaveReportTool(BaseTool):
    """
    Custom tool that writes the final research report to a markdown file.
    Demonstrates: tools that produce side-effects (I/O) beyond LLM text.
    """

    name: str = "save_report"
    description: str = (
        "Saves the final research report as a Markdown file in the ./output directory."
    )
    args_schema: Type[BaseModel] = SaveReportInput

    def _run(self, content: str, topic: str) -> str:
        os.makedirs("./output", exist_ok=True)
        safe_topic = topic.replace(" ", "_").lower()[:40]
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"./output/{safe_topic}_{timestamp}.md"

        with open(filename, "w", encoding="utf-8") as f:
            f.write(content)

        return f"Report saved to {filename}"

    async def _arun(self, content: str, topic: str) -> str:
        return self._run(content, topic)


# ── Export all tools ───────────────────────────────────────────────────────────

def get_custom_tools() -> list:
    """Return instantiated custom tools ready to bind to an agent."""
    return [
        WebScraperTool(),
        TextSummarizerTool(),
        SaveReportTool(),
    ]
