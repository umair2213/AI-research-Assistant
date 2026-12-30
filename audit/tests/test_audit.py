"""Regression tests from the audit.

Plain tests pin behaviour that works today. Tests marked `bug("F-xx")` describe the
correct behaviour and are expected to fail until that finding is fixed. They are
strict: once a fix lands the test "XPASSes" and fails the run, so remove the marker.
"""
import json
import urllib.request

import pytest

import fake_llm
from agents import report_editor
from agents.research_graph import run_research
from config import llm as cfg
from config.logging_setup import redact


def bug(finding):
    return pytest.mark.xfail(strict=True, reason=f"open audit finding {finding}")


REPORT = "# Solar Report\n\n## Executive Summary\nA full report body."


# ── pure functions and configuration ────────────────────────────────────────

def test_redact_masks_key():
    assert "abcdefgh12345678" not in redact("key sk-abcdefgh12345678 rejected")


@bug("F-39")
def test_redact_masks_quoted_key_name():
    assert "zzzzzzzz99999999" not in redact('{"api_key": "zzzzzzzz99999999"}')


def test_extract_urls_dedupes_and_strips_punctuation():
    assert report_editor.extract_urls("see https://a.test/x, https://a.test/x.") == ["https://a.test/x"]


@bug("F-45")
def test_extract_urls_keeps_balanced_parentheses():
    url = "https://en.wikipedia.org/wiki/Mercury_(planet)"
    assert report_editor.extract_urls(f"use {url}") == [url]


def test_editor_rejects_output_without_report():
    with pytest.raises(ValueError):
        report_editor._parse("<summary>x</summary>")


@bug("F-15")
def test_editor_rejects_truncated_output():
    with pytest.raises(ValueError):
        report_editor._parse("<summary>x</summary><report>\n# Cut off mid")


def test_ui_key_wins_over_env():
    assert cfg.make_config("openrouter", "", "typed-key-123456").api_key == "typed-key-123456"


def test_unknown_provider_is_rejected(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "nope")
    with pytest.raises(ValueError):
        cfg.env_config()


@bug("F-14")
def test_default_anthropic_model_accepts_app_temperature():
    config = cfg.make_config("anthropic", "", "fake-key-123456")
    cfg.build_chat_model(config, temperature=0)._get_request_payload("hi")


# ── tools ───────────────────────────────────────────────────────────────────

@bug("F-07")
def test_save_report_topic_with_slash(tmp_path, monkeypatch):
    from tools.custom_tools import SaveReportTool

    monkeypatch.chdir(tmp_path)
    SaveReportTool()._run("body", "CI/CD pipelines")
    assert list((tmp_path / "output").glob("*.md"))


@bug("F-07")
def test_save_report_cannot_leave_output_dir(tmp_path, monkeypatch):
    from tools.custom_tools import SaveReportTool

    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    SaveReportTool()._run("body", "../../escape")
    assert not list(tmp_path.glob("*.md")) and not list(work.glob("*.md"))


@bug("F-16")
def test_scraper_refuses_loopback(internal_page):
    from tools.custom_tools import WebScraperTool

    assert "INTERNAL-ONLY-CONTENT" not in WebScraperTool()._run(internal_page)


@bug("F-22")
def test_arxiv_query_requires_all_terms(monkeypatch):
    from mcp_server import research_mcp_server

    seen = []

    def fake_open(url, timeout=None):
        seen.append(url)
        raise OSError("offline")

    monkeypatch.setattr(urllib.request, "urlopen", fake_open)
    fn = getattr(research_mcp_server.fetch_arxiv_papers, "fn", research_mcp_server.fetch_arxiv_papers)
    fn("retrieval augmented generation")
    assert "AND" in seen[0] or "%22" in seen[0]


# ── pipeline against the fake LLM ───────────────────────────────────────────

def test_pipeline_returns_report(llm):
    llm[:] = [{"content": "plan"}, {"content": "done"}, {"content": REPORT}]
    assert run_research("solar panels")["report"] == REPORT


def test_editor_applies_edit(llm):
    llm[:] = [{"content": "<summary>Shortened.</summary><report>\n# New\n</report>"}]
    result = report_editor.edit_report("# Old", "shorten it")
    assert (result["report"], result["summary"]) == ("# New", "Shortened.")


@bug("F-12")
def test_save_then_confirm_keeps_full_report(llm):
    llm[:] = [{"content": "plan"}, {"content": "done"},
              {"tool_calls": [{"name": "save_report", "args": {"content": REPORT, "topic": "solar"}}]},
              {"content": "The report has been saved."}]
    assert run_research("solar")["report"] == REPORT


@bug("F-12")
def test_empty_answer_is_an_error(llm):
    llm[:] = [{"content": "plan"}, {"content": "done"}, {"content": ""}]
    with pytest.raises(Exception):
        run_research("solar")


@bug("F-24")
def test_looping_researcher_still_produces_report(llm):
    llm[:] = [{"content": "plan"},
              {"tool_calls": [{"name": "rag_retriever", "args": {"query": "q"}}], "loop": True}]
    assert run_research("solar")["report"]


@bug("F-03")
def test_concurrent_runs_get_only_their_own_events(llm):
    import threading

    llm[:] = [{"sleep": 0.5, "content": "ok", "loop": True}]
    events = {"ALPHA": [], "BRAVO": []}
    threads = [threading.Thread(target=run_research, args=(t,), kwargs={"status_callback": events[t].append})
               for t in events]
    # warm the store first so this test does not also exercise the initialisation race (F-23)
    run_research("warmup")
    threads[0].start()
    threading.Event().wait(0.7)
    threads[1].start()
    for t in threads:
        t.join(timeout=60)
    assert "BRAVO" not in json.dumps(events["ALPHA"]) and "ALPHA" not in json.dumps(events["BRAVO"])
    assert all(any(e["type"] == "complete" for e in got) for got in events.values())


@bug("F-04")
def test_second_run_does_not_retrieve_first_runs_text(llm):
    secret = "ALICE-PRIVATE-NOTE " * 20
    llm[:] = [{"content": "plan"}, {"content": secret}, {"content": REPORT}]
    run_research("alice topic")
    llm[:] = [{"content": "plan"}, {"content": "done"},
              {"tool_calls": [{"name": "rag_retriever", "args": {"query": "note"}}]}, {"content": REPORT}]
    state = run_research("bob topic")
    assert not any("ALICE-PRIVATE-NOTE" in str(m.content) for m in state["messages"])


@bug("F-02")
def test_vector_store_uses_the_callers_key(llm):
    from rag.retriever import get_vector_store

    with cfg.use_config(cfg.make_config("openrouter", "", "alice-key-123456")):
        get_vector_store()
    with cfg.use_config(cfg.make_config("openrouter", "", "bob-key-123456789")):
        store = get_vector_store()
    assert store._embedding_function.openai_api_key.get_secret_value() == "bob-key-123456789"


# ── saved chats ─────────────────────────────────────────────────────────────

def test_history_roundtrip(tmp_path, monkeypatch):
    import main

    monkeypatch.setattr(main, "SESSIONS_FILE", tmp_path / "history.json")
    main._save_sessions([{"topic": "t", "report": "r"}])
    assert main._load_sessions() == [{"topic": "t", "report": "r"}]


@bug("F-09")
def test_corrupt_history_is_preserved(tmp_path, monkeypatch):
    import main

    path = tmp_path / "history.json"
    monkeypatch.setattr(main, "SESSIONS_FILE", path)
    path.write_text('[{"topic": "old", "report": "r"', encoding="utf-8")
    main._save_sessions(main._load_sessions() + [{"topic": "new", "report": "r"}])
    assert any("old" in f.read_text() for f in tmp_path.iterdir())
