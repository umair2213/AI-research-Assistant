"""Scraper, search tools, MCP server functions and report files. No real network."""
import gzip
import json

import pytest

import tools.builtin_tools as builtin
from mcp_server import mcp_client
from mcp_server import research_mcp_server as server
from tools import safe_http
from tools.custom_tools import (TextSummarizerTool, WebScraperTool, get_custom_tools,
                                save_report_file)

HTML = {"Content-Type": "text/html"}


def scrape(url):
    return WebScraperTool()._run(url)


@pytest.mark.parametrize("url", [
    "http://127.0.0.1:9/x", "http://localhost/x", "http://10.0.0.1/", "http://169.254.169.254/latest",
    "http://[::1]/", "http://[::ffff:127.0.0.1]/", "http://0.0.0.0/", "http://2130706433/",
    "file:///etc/passwd", "ftp://example.com/x", "http://user:pw@example.com/", "not a url", "",
])
def test_scraper_refuses_unsafe_addresses(url):
    assert scrape(url).startswith("[WebScraperTool ERROR]")


def test_redirect_to_private_address_is_refused(web):
    web.pages["/r"] = (302, {"Location": "http://10.0.0.1/admin"}, b"")
    assert "not allowed" in scrape(web.base + "/r")


def test_redirect_is_followed_and_loop_stops(web):
    web.pages["/r"] = (302, {"Location": "/ok"}, b"")
    web.pages["/ok"] = (200, HTML, b"<p>landed</p>")
    web.pages["/loop"] = (302, {"Location": "/loop"}, b"")
    assert scrape(web.base + "/r") == "landed"
    assert "too many redirects" in scrape(web.base + "/loop")


def test_hidden_text_is_dropped(web):
    web.pages["/h"] = (200, HTML, b"<script>S</script><div style='display:none'>H1</div>"
                                  b"<div hidden>H2</div><p>visible\xe2\x80\x8b</p>")
    assert scrape(web.base + "/h") == "visible"


@pytest.mark.parametrize("headers,body,expect", [
    ({"Content-Type": "application/pdf"}, b"%PDF", "unsupported content type"),
    ({"Content-Type": "text/plain"}, b"a\x00b", "binary"),
    ({"Content-Type": "text/html"}, b"<p></p>", "no readable text"),
])
def test_unreadable_pages(web, headers, body, expect):
    web.pages["/x"] = (200, headers, body)
    assert expect in scrape(web.base + "/x")


def test_download_is_capped_even_when_compressed(web):
    bomb = gzip.compress(b"a" * (20 * 1024 * 1024))
    web.pages["/z"] = (200, {"Content-Type": "text/plain", "Content-Encoding": "gzip"}, bomb)
    response = safe_http.fetch(web.base + "/z", timeout=10)
    assert response.truncated and len(response.content) == safe_http.MAX_BYTES
    assert len(scrape(web.base + "/z")) <= 8000


def test_http_error_is_reported(web):
    assert "HTTP 404" in scrape(web.base + "/missing")


def test_model_has_no_file_tool():
    assert {t.name for t in get_custom_tools()} == {"web_scraper", "text_summarizer"}


def test_summarizer(llm):
    llm[:] = [{"content": [{"type": "text", "text": "- point"}]}, {"content": ""}]
    assert TextSummarizerTool()._run("text", "focus") == "- point"
    assert "ERROR]" in TextSummarizerTool()._run("text")


@pytest.mark.parametrize("topic", ["CI/CD pipelines", "../../escape", "/etc/passwd", "...", "", "é" * 300,
                                   "a\x00b", "CON: <x>|?*"])
def test_report_files_stay_inside_output(sandbox, topic):
    path = save_report_file("body \udcff", topic)
    assert path.parent == sandbox / "output" and path.suffix == ".md" and path.exists()


def test_report_files_are_never_overwritten():
    paths = {save_report_file(str(i), "same") for i in range(5)}
    assert len(paths) == 5


# ── search tools ────────────────────────────────────────────────────────────

FEED = (b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/1</id>'
        b"<title>T</title><summary>A</summary><author><name>Ann B Smith</name></author>"
        b"<published>2024-01-02</published></entry></feed>")


def reply(body, status=200):
    return safe_http.Response(status, "application/json", body, False)


def test_arxiv_requires_all_terms_over_https(monkeypatch):
    seen = []

    def fetch(url, **kw):
        seen.append((url, kw["params"]))
        return reply(FEED)

    monkeypatch.setattr(server, "fetch", fetch)
    papers = json.loads(server.fetch_arxiv_papers("the latest retrieval augmented generation"))["papers"]
    url, params = seen[0]
    assert url.startswith("https://") and params["sortBy"] == "relevance"
    assert params["search_query"] == "all:retrieval AND all:augmented AND all:generation"
    assert papers[0]["url"] == "https://arxiv.org/abs/1"


def test_arxiv_failures_are_messages(monkeypatch):
    def fail(*a, **k):
        raise safe_http.FetchError("timed out")

    monkeypatch.setattr(server, "fetch", fail)
    assert mcp_client._call_local_mcp_tool("fetch_arxiv_papers", {"query": "x"}).startswith("[MCP ERROR]")
    assert mcp_client._call_local_mcp_tool("nope", {}).startswith("[MCP ERROR]")


def test_citation():
    out = server.format_citation("A title.", ["Ann Bea Smith", "Lee, Chi-Wa"], published="2024-01-02")
    assert out.startswith("Smith, A. B., & Lee, C.-W. (2024). A title.")
    tool = mcp_client.get_local_mcp_tools()[1]
    assert "Citation ERROR" in tool.invoke("not json") and "Citation ERROR" in tool.invoke("{}")
    assert "(n.d.)" in tool.invoke(json.dumps({"title": "T", "authors": "A B", "abstract": "x"}))


def test_wikipedia_and_tavily(monkeypatch):
    page = {"query": {"pages": [{"index": 1, "title": "Sun", "fullurl": "https://w/Sun", "extract": "star"}]}}
    monkeypatch.setattr(builtin, "fetch", lambda *a, **k: reply(json.dumps(page).encode()))
    assert builtin.wikipedia_search("sun").startswith("Page: Sun\nURL: https://w/Sun")
    hits = {"results": [{"title": "t", "url": "u", "content": "c"}]}
    monkeypatch.setattr(builtin, "fetch", lambda *a, **k: reply(json.dumps(hits).encode()))
    assert json.loads(builtin.tavily_search("q"))["results"][0]["url"] == "u"
    monkeypatch.setattr(builtin, "fetch", lambda *a, **k: reply(b"not json"))
    assert builtin.tavily_search("q").startswith("[Tavily ERROR]")
    assert builtin.wikipedia_search("q").startswith("[Wikipedia ERROR]")


def test_brave(monkeypatch):
    monkeypatch.setattr(mcp_client.settings, "BRAVE_API_KEY", "", raising=False)
    assert mcp_client.get_remote_mcp_tools() == []
    monkeypatch.setattr(mcp_client.settings, "BRAVE_API_KEY", "brave-key-123456", raising=False)
    body = {"web": {"results": [{"title": "t", "url": "https://u", "description": "d"}]}}
    monkeypatch.setattr(mcp_client, "fetch", lambda *a, **k: reply(json.dumps(body).encode()))
    tool = mcp_client.get_remote_mcp_tools()[0]
    assert "https://u" in tool.invoke("q")
    monkeypatch.setattr(mcp_client, "fetch", lambda *a, **k: reply(b"<"))
    assert tool.invoke("q").startswith("[Brave MCP ERROR]")
