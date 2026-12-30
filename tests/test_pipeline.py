"""The research graph and the report editor against the fake LLM."""
import json
import threading

import pytest

import fake_llm
from agents import report_editor
from agents.research_graph import run_research
from agents.sources import find_urls, is_failure
from config.errors import AuthError, QuotaError, RunCancelled, RunError
from conftest import chat_requests

REPORT = "# Solar Report\n\n## Executive Summary\nA full report body."
DONE = {"content": "research finished"}


def call(name, **args):
    return {"name": name, "args": args}


def test_run_without_sources_delivers_report_with_warning(llm):
    llm[:] = [DONE, {"content": REPORT}]
    result = run_research("solar panels")
    assert result["report"].endswith(REPORT)
    assert result["report"].startswith("> **Warning:**")
    assert any("No sources" in w for w in result["warnings"])
    assert len(chat_requests()) == 2  # no supervisor call


def test_chatter_is_not_taken_as_the_report(llm):
    llm[:] = [DONE, {"content": "I saved it."}, {"content": REPORT}]
    assert run_research("solar")["report"].endswith(REPORT)


def test_empty_answers_are_an_error(llm):
    llm[:] = [DONE, {"content": ""}, {"content": ""}]
    with pytest.raises(RunError, match="did not return a report"):
        run_research("solar")


def test_cut_off_report_is_flagged(llm):
    llm[:] = [DONE, {"content": REPORT, "finish_reason": "length"},
              {"content": REPORT, "finish_reason": "length"}]
    assert any("cut off" in w for w in run_research("solar")["warnings"])


def test_block_content_becomes_text(llm):
    llm[:] = [DONE, {"content": [{"type": "text", "text": REPORT}]}]
    report = run_research("solar")["report"]
    assert isinstance(report, str) and report.endswith(REPORT)


@pytest.mark.parametrize("status,error,requests", [(429, QuotaError, 4), (401, AuthError, 1)])
def test_provider_errors_are_short_and_bounded(llm, status, error, requests):
    llm[:] = [{"status": status, "message": "SECRET-PAYLOAD", "loop": True}]
    with pytest.raises(error) as caught:
        run_research("solar")
    assert "SECRET-PAYLOAD" not in str(caught.value)
    assert len(chat_requests()) == requests


def test_looping_researcher_still_produces_report(llm):
    looping = {"tool_calls": [call("format_citation_mcp", paper_json="nope")]}
    llm[:] = [looping] * 5 + [{"content": REPORT}]  # a failed call is retried once
    result = run_research("solar")
    assert result["report"].endswith(REPORT)
    assert any("stuck" in w for w in result["warnings"])


def test_bad_tool_calls_are_answered(llm):
    llm[:] = [{"tool_calls": [call("save_report", content="x", topic="y"), call("no_such_tool")]},
              DONE, {"content": REPORT}]
    result = run_research("solar")
    answers = [m.content for m in result["messages"] if m.type == "tool"]
    assert len(answers) == 2 and all("no tool called that" in a for a in answers)


def test_sources_are_indexed_retrieved_and_cited(llm, web):
    web.pages["/a"] = (200, {"Content-Type": "text/html"}, b"<p>PHOTOVOLTAIC-FACT from a page</p>")
    llm[:] = [{"tool_calls": [call("web_scraper", url=web.base + "/a")]}, DONE,
              {"tool_calls": [call("rag_retriever", query="fact")]},
              {"content": REPORT + f"\n\n## References\n- {web.base}/a"}]
    result = run_research("solar")
    assert result["warnings"] == []
    assert any("PHOTOVOLTAIC-FACT" in json.dumps(r["body"]) for r in chat_requests()[2:])
    assert any(e["path"].endswith("/embeddings") for e in fake_llm.LOG)


def test_runs_do_not_share_the_knowledge_base(llm, web):
    web.pages["/a"] = (200, {"Content-Type": "text/plain"}, b"ALICE-PRIVATE-NOTE " * 20)
    llm[:] = [{"tool_calls": [call("web_scraper", url=web.base + "/a")]}, DONE, {"content": REPORT}]
    run_research("alice")
    web.pages["/b"] = (200, {"Content-Type": "text/plain"}, b"bob material " * 20)
    fake_llm.LOG.clear()
    llm[:] = [{"tool_calls": [call("web_scraper", url=web.base + "/b")]}, DONE,
              {"tool_calls": [call("rag_retriever", query="note")]}, {"content": REPORT}]
    run_research("bob")
    assert "ALICE-PRIVATE-NOTE" not in json.dumps([r["body"] for r in chat_requests()])


def test_concurrent_runs_get_only_their_own_events(llm):
    llm[:] = [{"sleep": 0.3, "content": REPORT, "loop": True}]
    events = {"ALPHA": [], "BRAVO": []}
    results = {}

    def go(topic):
        results[topic] = run_research(topic, status_callback=events[topic].append)

    threads = [threading.Thread(target=go, args=(t,)) for t in events]
    for t in threads:
        t.start()
    for t in threads:
        t.join(60)
    assert set(results) == set(events)
    assert "BRAVO" not in json.dumps(events["ALPHA"]) and "ALPHA" not in json.dumps(events["BRAVO"])
    assert all(any(e["type"] == "complete" for e in got) for got in events.values())


def test_cancel_stops_the_run(llm):
    llm[:] = [{"sleep": 2, "content": REPORT, "loop": True}]
    cancel = threading.Event()
    threading.Timer(0.3, cancel.set).start()
    with pytest.raises(RunCancelled):
        run_research("solar", cancel_event=cancel)


def test_failure_detection():
    assert is_failure("[WebScraperTool ERROR] x") and is_failure("") and is_failure('{"results": []}')
    assert not is_failure("plain page text")


# ── editor ──────────────────────────────────────────────────────────────────

def edited(body="# New"):
    return {"content": f"<summary>Shortened.</summary><report>\n{body}\n</report>"}


def test_editor_applies_edit(llm):
    llm[:] = [edited()]
    result = report_editor.edit_report("# Old", "shorten it")
    assert (result["report"], result["summary"]) == ("# New", "Shortened.")


@pytest.mark.parametrize("answer", [
    {"content": "<summary>x</summary>"},
    {"content": "<summary>x</summary><report>\n# Cut off mid"},
    {"content": "<report>\n</report>"},
    {"content": "<report># looks whole</report>", "finish_reason": "length"},
])
def test_editor_rejects_unusable_output(llm, answer):
    llm[:] = [answer]
    with pytest.raises(RunError):
        report_editor.edit_report("# Old", "shorten it")


@pytest.mark.parametrize("url", [
    "https://en.wikipedia.org/wiki/Mercury_(planet)",
    "https://a.test/f(x)_(y)",
])
def test_links_keep_balanced_parentheses(url):
    assert report_editor.extract_urls(f"use {url}.") == [url]
    assert report_editor.extract_urls(f"(see {url})") == [url]
    assert report_editor.extract_urls(f"[t]({url})") == [url]


def test_links_are_deduplicated_and_stripped():
    assert find_urls("see https://a.test/x, **https://a.test/y**") == ["https://a.test/x", "https://a.test/y"]
    assert report_editor.extract_urls("https://a.test/x https://a.test/x.") == ["https://a.test/x"]


def test_editor_reports_failed_and_skipped_links(llm, web):
    web.pages["/1"] = (200, {"Content-Type": "text/plain"}, b"page one")
    urls = [f"{web.base}/{i}" for i in range(1, 8)]
    llm[:] = [edited()]
    result = report_editor.edit_report("# Old", "add " + " ".join(urls))
    assert result["links"] == [(urls[0], True)] + [(u, False) for u in urls[1:5]]
    assert result["skipped_links"] == urls[5:]
    assert "page one" in json.dumps(chat_requests()[-1]["body"])


# ── source collection ───────────────────────────────────────────────────────

def test_sources_from_each_result_shape():
    from agents.sources import extract_sources, result_text

    search = json.dumps({"results": [{"url": "https://a", "title": "A", "content": "c"}, "junk"]})
    assert [s.url for s in extract_sources("tavily_search_results", {}, search)] == ["https://a"]
    papers = json.dumps({"papers": [{"url": "https://p", "title": "P", "abstract": "a"}]})
    assert extract_sources("arxiv_search_mcp", {}, papers)[0].text == "P\na"
    wiki = "Page: Sun\nSummary: star\n\nPage: Moon\nURL: https://w/Moon\nSummary: rock"
    assert [s.url for s in extract_sources("wikipedia", {}, wiki)] == [
        "https://en.wikipedia.org/wiki/Sun", "https://w/Moon"]
    brave = "**One**\nURL: https://one\n\n---\n**Two**\nURL: https://two\n"
    assert [s.url for s in extract_sources("brave_search_remote_mcp", {}, brave)] == ["https://one", "https://two"]
    assert extract_sources("text_summarizer", {}, "model text") == []
    assert extract_sources("web_scraper", {"url": "u"}, "[WebScraperTool ERROR] no") == []
    assert result_text([{"type": "text", "text": "t"}]) == "t" and result_text({"a": 1}) == '{"a": 1}'
