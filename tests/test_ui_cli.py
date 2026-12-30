"""The Streamlit page (headless AppTest) and the command line."""
import os
import signal
import subprocess
import sys
import time

import pytest
from streamlit.testing.v1 import AppTest

import main
from app import auth
from conftest import ROOT, TESTS
from storage.history import get_history, new_record

REPORT = "# R\n\n## Executive Summary\nbody"


def page():
    def script():
        import main

        main.streamlit_app()

    return AppTest.from_function(script, default_timeout=30)


def until(at, ready, seconds=30):
    end = time.time() + seconds
    while time.time() < end:
        at.run()
        assert not at.exception, at.exception
        if ready(at):
            return at
        time.sleep(0.1)
    raise AssertionError("page never reached the expected state")


def texts(elements):
    return " | ".join(str(e.value) for e in elements)


def press(at, label):
    at.button[[b.label for b in at.button].index(label)].click()
    return at.run()


def test_research_then_edit_undo_and_delete(llm):
    llm[:] = [{"content": "done"}, {"content": REPORT}]
    at = page().run()
    at.chat_input[0].set_value("solar").run()
    until(at, lambda a: any(h.value == "Research report" for h in a.header))
    history = get_history()
    assert len(history.list()) == 1 and "No sources" in texts(at.warning)
    chat_id = history.list()[0]["id"]

    llm[:] = [{"content": "<summary>Did it.</summary><report># Edited</report>"}]
    at.chat_input[0].set_value("change it").run()
    until(at, lambda a: history.get(chat_id)["report"] == "# Edited" and not a.button(key="undo_edit").disabled)
    at.button(key="undo_edit").click().run()
    assert history.get(chat_id)["report"].endswith(REPORT)

    at.text_area[0].set_value("# By hand")
    press(at, "Save my edits")
    assert history.get(chat_id)["report"] == "# By hand"  # one click saves

    at.button(key="clear_hist").click().run()
    assert history.list() and "cannot be undone" in texts(at.warning)
    at.button(key="cancel_clear").click().run()
    assert history.list()
    at.button(key="clear_hist").click().run()
    at.button(key="confirm_clear").click().run()
    assert history.list() == []


def test_running_job_locks_the_page_and_can_be_cancelled(llm):
    llm[:] = [{"sleep": 2, "content": REPORT, "loop": True}]
    at = page().run()
    at.chat_input[0].set_value("slow").run()
    assert at.chat_input[0].disabled and at.button(key="new_chat").disabled
    job = at.query_params["job"]
    reloaded = page()
    reloaded.query_params["job"] = job[0] if isinstance(job, list) else job
    assert reloaded.run().chat_input[0].disabled  # a reload finds the run again
    at.button(key="cancel_job").click().run()
    assert "Research cancelled" in texts(at.info)
    time.sleep(2.5)
    assert get_history().list() == []


def test_failed_run_and_unknown_job(llm):
    llm[:] = [{"status": 401, "loop": True}]
    at = page().run()
    at.chat_input[0].set_value("x").run()
    until(at, lambda a: a.error)
    assert "rejected the API key" in texts(at.error)
    stale = page()
    stale.query_params["job"] = "gone"
    assert "no longer available" in texts(stale.run().info)


def test_change_from_another_tab_is_shown_not_overwritten():
    history = get_history()
    record = history.add(new_record("t", "# v1"))
    at = page().run()
    at.button(key=f"hist_{record['id']}").click().run()
    history.update({**history.get(record["id"]), "report": "# v2"})
    at.text_area[0].set_value("# stale")
    press(at, "Save my edits")
    assert history.get(record["id"])["report"] == "# v2" and "another tab" in texts(at.warning)
    history.delete_all()
    assert "was deleted" in texts(at.run().info)


def test_no_key_message(llm, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY")
    at = page().run()
    at.chat_input[0].set_value("x").run()
    assert "No API key" in texts(at.error) and get_history().list() == []


def test_password_gate(monkeypatch):
    monkeypatch.setenv("APP_PASSWORD", "open-sesame-123")
    monkeypatch.setattr(auth, "WRONG_PASSWORD_DELAY", 0.0)
    get_history().add(new_record("PRIVATE-TOPIC", "r"))
    at = page().run()
    assert not at.chat_input and not at.sidebar.button
    at.text_input(key="password").set_value("nope")
    press(at, "Sign in")
    assert "Wrong password" in texts(at.error) and not at.chat_input
    at.text_input(key="password").set_value("open-sesame-123")
    press(at, "Sign in")
    assert at.chat_input


def test_server_defaults_are_safe():
    config = (ROOT / ".streamlit" / "config.toml").read_text()
    assert 'address = "127.0.0.1"' in config and 'showErrorDetails = "none"' in config
    devcontainer = ROOT / ".devcontainer" / "devcontainer.json"
    if devcontainer.exists():
        text = devcontainer.read_text()
        assert "enableCORS false" not in text and "enableXsrfProtection false" not in text


# ── command line ────────────────────────────────────────────────────────────

def cli(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["main.py", *args])
    try:
        main.main()
    except SystemExit as exit_:
        return exit_.code
    return 0


def test_cli_saves_the_report_and_prints_its_path(llm, monkeypatch, capsys, sandbox):
    llm[:] = [{"content": "done"}, {"content": REPORT}]
    assert cli(monkeypatch, "arrays a[/] [bold]") == 0
    out = capsys.readouterr().out
    assert "arrays a[/] [bold]" in out
    (path,) = (sandbox / "output").glob("*.md")
    assert str(path) in out.replace("\n", "") and path.read_text(encoding="utf-8").endswith(REPORT)


@pytest.mark.parametrize("args,code", [
    (["--bogus"], 2), (["a", "--topic", "b"], 2), (["   "], 2), (["--topic", ""], 2), (["--help"], 0),
])
def test_cli_arguments(monkeypatch, capsys, args, code):
    assert cli(monkeypatch, *args) == code


def test_cli_failures_exit_non_zero(llm, monkeypatch, capsys):
    llm[:] = [{"status": 401, "loop": True}]
    assert cli(monkeypatch, "--topic", "x[/]") == 1
    assert "rejected the API key" in capsys.readouterr().out


def test_cli_unwritable_output(llm, monkeypatch, capsys, sandbox):
    (sandbox / "output").write_text("not a folder")
    llm[:] = [{"content": "done"}, {"content": REPORT}]
    assert cli(monkeypatch, "x") == 1
    out = capsys.readouterr().out
    assert "could not be saved" in out and "Report saved to" not in out


@pytest.mark.parametrize("interrupt", [EOFError, KeyboardInterrupt])
def test_cli_interrupted_prompt(monkeypatch, capsys, interrupt):
    def stop(*a):
        raise interrupt

    monkeypatch.setattr("builtins.input", stop)
    assert cli(monkeypatch) == 130
    assert "Cancelled" in capsys.readouterr().out


@pytest.mark.skipif(os.name != "posix", reason="POSIX signals")
def test_cli_real_process_with_closed_stdin(sandbox):
    code = ("import dotenv,sys; dotenv.load_dotenv=lambda *a,**k: False; "
            f"sys.path[:0]=[{str(ROOT)!r},{str(TESTS)!r}]; import main; sys.argv=['main.py']; main.main()")
    done = subprocess.run([sys.executable, "-B", "-c", code], input="", capture_output=True, text=True,
                          cwd=sandbox, timeout=120, preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))
    assert done.returncode == 130 and "Traceback" not in done.stderr
