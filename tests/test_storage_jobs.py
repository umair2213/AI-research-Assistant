"""Saved chats, background jobs, the password check and safe rendering."""
import json
import time

import pytest

from app import auth, jobs
from app.render import log_html, no_images, plain
from config.llm import make_config
from storage.history import ChatChanged, ChatMissing, History, StorageError, get_history, new_record

REPORT = "# Report\n\n## Summary\nA body long enough to count."


@pytest.fixture
def store(sandbox):
    return get_history()


def test_roundtrip_and_order(store):
    first = store.add(new_record("one", "r1", chat=[{"role": "user", "text": "é"}]))
    store.add(new_record("two", "r2"))
    assert [c["topic"] for c in store.list()] == ["two", "one"]
    assert store.get(first["id"])["chat"] == [{"role": "user", "text": "é"}]


def test_stale_writer_cannot_overwrite_or_resurrect(store, sandbox):
    record = store.add(new_record("t", "v1"))
    other = History(sandbox / "sessions", sandbox / "output")
    other.update({**other.get(record["id"]), "report": "v2"})
    with pytest.raises(ChatChanged):
        store.update({**record, "report": "stale"})
    assert store.get(record["id"])["report"] == "v2"
    other.delete_all()
    with pytest.raises(ChatMissing):
        store.update({**record, "report": "stale"})
    assert store.list() == []


def test_delete_all_removes_recorded_files_only(store, sandbox):
    out = sandbox / "output"
    out.mkdir()
    mine, other, outside = out / "mine.md", out / "other.md", sandbox / "outside.md"
    for f in (mine, other, outside):
        f.write_text("x")
    (sandbox / "sessions").mkdir()
    (sandbox / "sessions" / "history.json").write_text("[]")
    store.add(new_record("t", "PRIVATE-REPORT-TEXT", files=[str(mine), str(outside)]))
    assert store.delete_all() == 0
    assert not mine.exists() and other.exists() and outside.exists()
    assert not (sandbox / "sessions" / "history.json").exists()
    assert b"PRIVATE-REPORT-TEXT" not in store.db_path.read_bytes()


def test_old_json_is_imported_once_and_kept(sandbox):
    folder = sandbox / "sessions"
    folder.mkdir()
    items = [{"topic": "old", "report": [{"type": "text", "text": "r"}], "ts": "x",
              "log": ['<div class="ara-log-line is-tool">Calling <strong>x</strong> &amp;</div>'],
              "chat": [{"role": "user", "text": "hi"}, {"role": "system", "text": "no"}]}]
    (folder / "history.json").write_text(json.dumps(items))
    store = History(folder, sandbox / "output")
    record = store.get(store.list()[0]["id"])
    assert record["report"] == "r" and record["log"] == [{"type": "tool_call", "message": "Calling **x** &"}]
    assert record["chat"] == [{"role": "user", "text": "hi"}]
    assert len(History(folder, sandbox / "output").list()) == 1
    assert (folder / "history.json").exists()


@pytest.mark.parametrize("content", [b'[{"topic": "old", "report": "r"', b"{}", b"\xff\xfe",
                                     b'[{"topic": "a", "report": "r"}, 5]'])
def test_corrupt_json_is_preserved(sandbox, content):
    folder = sandbox / "sessions"
    folder.mkdir()
    (folder / "history.json").write_bytes(content)
    store = History(folder, sandbox / "output")
    store.add(new_record("new", "r"))
    copies = list(folder.glob("history.json.corrupt-*"))
    assert copies and copies[0].read_bytes() == content and store.notices


def test_corrupt_database_is_moved_aside(sandbox):
    folder = sandbox / "sessions"
    folder.mkdir()
    (folder / "history.db").write_bytes(b"this is not a database" * 100)
    store = History(folder, sandbox / "output")
    assert store.list() == []
    assert list(folder.glob("history.db.corrupt-*")) and store.notices


def test_unusable_storage_is_an_error(sandbox):
    (sandbox / "sessions").write_text("a file, not a folder")
    with pytest.raises(StorageError):
        History(sandbox / "sessions", sandbox / "output").list()


# ── jobs ────────────────────────────────────────────────────────────────────

def finish(job, seconds=30):
    end = time.time() + seconds
    while job.status == "running" and time.time() < end:
        time.sleep(0.02)
    return job


def config():
    return make_config("openrouter", "")


def test_research_job_saves_its_own_result(llm, store):
    llm[:] = [{"content": "done"}, {"content": REPORT}]
    job = finish(jobs.start_research("solar", config(), store))
    assert job.status == "done" and jobs.get(job.id) is job
    record = store.get(job.record["id"])
    assert record["report"].endswith(REPORT) and record["log"] and record["warnings"]
    assert open(record["files"][0], encoding="utf-8").read() == record["report"]


def test_cancelled_research_saves_nothing(llm, store, sandbox):
    llm[:] = [{"sleep": 1, "content": REPORT, "loop": True}]
    job = jobs.start_research("solar", config(), store)
    time.sleep(0.2)
    assert job.cancel() and not job.cancel()
    time.sleep(2.5)
    assert job.status == "cancelled" and store.list() == [] and not list((sandbox / "output").glob("*"))


def test_failed_research_has_safe_message(llm, store):
    llm[:] = [{"status": 401, "message": "SECRET", "loop": True}]
    job = finish(jobs.start_research("solar", config(), store))
    assert job.status == "error" and "rejected the API key" in job.error and store.list() == []


def test_edit_job_keeps_version_and_records_links(llm, store):
    record = store.add(new_record("t", "# Old"))
    llm[:] = [{"content": "<summary>Done.</summary><report># New</report>"}]
    job = finish(jobs.start_edit(record, "change", config(), store))
    saved = store.get(record["id"])
    assert job.status == "done" and saved["report"] == "# New" and saved["versions"] == ["# Old"]
    assert [m["role"] for m in saved["chat"]] == ["user", "assistant"]


def test_failed_edit_keeps_report_and_request(llm, store):
    record = store.add(new_record("t", "# Old"))
    llm[:] = [{"content": "<report># cut"}]
    finish(jobs.start_edit(record, "change", config(), store))
    saved = store.get(record["id"])
    assert saved["report"] == "# Old" and saved["versions"] == []
    assert saved["chat"][0]["text"] == "change" and "Could not update" in saved["chat"][1]["text"]


def test_edit_of_a_chat_changed_elsewhere_is_not_saved(llm, store):
    record = store.add(new_record("t", "# Old"))
    store.update({**record, "report": "# Theirs"})
    llm[:] = [{"content": "<report># Mine</report>"}]
    job = finish(jobs.start_edit(record, "change", config(), store))
    assert job.status == "error" and "another tab" in job.error
    assert store.get(record["id"])["report"] == "# Theirs"


def test_edit_reply_lists_links():
    text = jobs.edit_reply({"summary": "s", "links": [("https://a", False)], "skipped_links": ["https://b"]})
    assert "Could not read https://a" in text and "too many links) https://b" in text


def test_unexpected_errors_show_only_the_class():
    assert "secret" not in jobs.error_text(KeyError("secret"))


# ── password and rendering ──────────────────────────────────────────────────

def test_password(monkeypatch):
    assert auth.password() == ""
    monkeypatch.setenv("APP_PASSWORD", "  pässword-123 ")
    monkeypatch.setattr(auth, "WRONG_PASSWORD_DELAY", 0.3)
    assert auth.check("pässword-123")
    started = time.monotonic()
    assert not auth.check("wrong") and not auth.check("")
    assert time.monotonic() - started >= 0.6


@pytest.mark.parametrize("text", ["![x](http://c/i.png)", "![](http://c/i.png)", "![a][r]\n\n[r]: http://c/i"])
def test_images_become_links(text):
    assert "![" not in no_images(text)


def test_plain_and_log_html():
    assert plain("**a** [b](c)") == r"\*\*a\*\* \[b\]\(c\)"
    out = log_html([{"type": "tool_call", "message": "<img src=x> **bold**"}])
    assert "<img" not in out and "<strong>bold</strong>" in out and "is-tool" in out
