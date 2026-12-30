"""
app/jobs.py
───────────
Research and edit runs as background jobs that outlive the browser page.

A job runs in its own thread and saves its own result, so a refresh, a closed
tab or any click cannot lose it. The registry lives in this process: jobs
survive page reloads, not a server restart.
"""

from __future__ import annotations

import threading
import time
import uuid
from pathlib import Path
from typing import Callable, Optional

from agents.report_editor import edit_report
from agents.research_graph import run_research
from config.errors import RunCancelled, RunError
from config.llm import LLMConfig, MissingKeyError, as_text
from config.logging_setup import get_logger, redact, safe_error
from storage.history import ChatChanged, ChatsDeleted, History, StorageError, new_record
from tools.custom_tools import save_report_file

log = get_logger("jobs")

KEEP_FINISHED_SECONDS = 3600


DELETED_NOTE = "Stopped because all chats were deleted."


class EditInProgress(RuntimeError):
    """This chat already has an edit running."""


def error_text(exc: BaseException) -> str:
    """A short message that is safe to show for any failure."""
    if isinstance(exc, (RunError, MissingKeyError)):
        return str(exc)
    if isinstance(exc, ValueError):
        return redact(str(exc))
    return f"Something went wrong ({type(exc).__name__}). See the log for details."


class Job:
    def __init__(self, kind: str, topic: str, instruction: str = "", record: Optional[dict] = None):
        self.id = uuid.uuid4().hex
        self.kind = kind                  # "research" | "edit"
        self.topic = topic
        self.instruction = instruction
        self.record = record              # the chat being edited, then the result
        self.events: list[dict] = []
        self.status = "running"           # running | done | error | cancelled
        self.error = ""
        self.save_error = ""              # set when the result exists only in memory
        self.note = ""                    # why it was cancelled, if not by this tab
        self.history: Optional[History] = None
        self.generation: Optional[int] = None   # History.generation() at the start
        self.cancel_event = threading.Event()
        self.started = time.time()
        self.finished = 0.0
        self._lock = threading.Lock()

    def add_event(self, event) -> None:
        if isinstance(event, str):        # edit_report reports plain strings
            event = {"type": "info", "message": event}
        self.events.append(dict(event))   # list.append is atomic

    def cancel(self, note: str = "") -> bool:
        """Stop waiting for this job and discard whatever it still produces."""
        with self._lock:
            if self.status != "running":
                return False
            self.note = note
            self.cancel_event.set()
            self._finish("cancelled")
            return True

    def _finish(self, status: str) -> None:
        self.finished = time.time()
        self.status = status


_jobs: dict[str, Job] = {}
_jobs_lock = threading.Lock()


def get(job_id: str) -> Optional[Job]:
    with _jobs_lock:
        return _jobs.get(job_id)


def _start(job: Job, work: Callable[[Job], None]) -> Job:
    def run() -> None:
        try:
            work(job)
        except RunCancelled:
            job.cancel()
        except Exception as exc:
            log.error("%s job failed: %s", job.kind, safe_error(exc))
            with job._lock:
                if job.status == "running":
                    job.error = error_text(exc)
                    job._finish("error")

    with _jobs_lock:
        cutoff = time.time() - KEEP_FINISHED_SECONDS
        for old in [j.id for j in _jobs.values() if j.status != "running" and j.finished < cutoff]:
            del _jobs[old]
        chat_id = job.record["id"] if job.kind == "edit" else None
        if chat_id and any(j.kind == "edit" and j.status == "running" and j.history is job.history
                           and j.record and j.record["id"] == chat_id for j in _jobs.values()):
            raise EditInProgress("An edit of this chat is already running in another tab. "
                                 "Your request was not sent; send it again when that one has finished.")
        _jobs[job.id] = job
    threading.Thread(target=run, name=f"job-{job.kind}", daemon=True).start()
    return job


def start_research(topic: str, config: LLMConfig, history: History) -> Job:
    def work(job: Job) -> None:
        result = run_research(topic, status_callback=job.add_event, llm_config=config,
                              cancel_event=job.cancel_event)
        report = as_text(result.get("report") or "")
        if not report.strip():
            raise RunError("The research produced no report. Please try again.")
        warnings = list(result.get("warnings") or [])
        with job._lock:                   # from here a cancel is too late
            if job.status != "running":
                return
            files = []
            try:
                files.append(str(save_report_file(report, topic)))
            except OSError as exc:
                log.warning("report file not written: %s", safe_error(exc))
                warnings.append("The report could not be saved as a file in output/.")
            record = new_record(
                topic, report, elapsed=time.time() - job.started, warnings=warnings, files=files,
                log=[{"type": e.get("type", ""), "message": e.get("message", "")} for e in job.events])
            try:
                record = history.add(record, job.generation)
            except ChatsDeleted:
                for name in files:
                    try:
                        Path(name).unlink(missing_ok=True)
                    except OSError as exc:
                        log.error("could not delete a saved file: %s", safe_error(exc))
                job.note = DELETED_NOTE
                job._finish("cancelled")
                return
            except StorageError as exc:
                job.save_error = str(exc)
            job.record = record
            job._finish("done")

    job = Job("research", topic)
    job.history = history
    try:
        job.generation = history.generation()
    except StorageError as exc:           # the run still works; saving will report it
        log.warning("history unavailable at start: %s", safe_error(exc))
    return _start(job, work)


def delete_all(history: History) -> int:
    """Delete every chat and stop the runs started before. Returns History.delete_all()."""
    failed = history.delete_all()         # from here those runs can no longer save
    generation = history.generation()
    with _jobs_lock:
        running = [j for j in _jobs.values() if j.history is history and j.status == "running"]
    for job in running:                   # stop paying for results nobody will keep
        if job.kind == "edit" or (job.generation is not None and job.generation < generation):
            job.cancel(DELETED_NOTE)
    return failed


def edit_reply(result: dict) -> str:
    reply = as_text(result.get("summary") or "Report updated.")
    lines = [f"- {'✅ Read' if ok else '⚠️ Could not read'} {url}" for url, ok in result.get("links") or []]
    lines += [f"- ⚠️ Not read (too many links) {url}" for url in result.get("skipped_links") or []]
    return reply + ("\n\n" + "\n".join(lines) if lines else "")


def start_edit(record: dict, instruction: str, config: LLMConfig, history: History) -> Job:
    def keep_request(chat_id: str) -> Optional[StorageError]:
        """The chat moved on, so the result cannot apply. Keep what the user asked for."""
        note = "Not applied: the report was changed while this edit was running. Send it again if you still want it."
        try:
            fresh = history.get(chat_id)
            history.update({**fresh, "chat": fresh["chat"] + [
                {"role": "user", "text": instruction}, {"role": "assistant", "text": note}]})
        except (StorageError, TypeError) as exc:    # TypeError: deleted meanwhile
            log.warning("edit request not recorded: %s", safe_error(exc))
            return None
        return ChatChanged("This chat was changed in another tab, so the edit was not applied. "
                           "Your request is kept in the conversation.")

    def save(job: Job, updated: dict) -> None:
        if updated["id"] is not None:
            try:
                updated = history.update(updated)
            except StorageError as exc:
                if isinstance(exc, ChatChanged):
                    exc = keep_request(updated["id"]) or exc
                job.record = None         # reload from storage rather than show unsaved text
                job.error = str(exc)
                job._finish("error")
                return
        job.record = updated
        job._finish("done")

    def work(job: Job) -> None:
        asked = {"role": "user", "text": instruction}
        try:
            result = edit_report(record["report"], instruction, llm_config=config,
                                 status=job.add_event, cancel_event=job.cancel_event)
            report = as_text(result.get("report") or "")
            if not report.strip():
                raise RunError("The model returned an empty report.")
            changed = {"report": report, "versions": (record["versions"] + [record["report"]])[-20:]}
            reply = edit_reply(result)
        except RunCancelled:
            raise
        except Exception as exc:          # recorded in the thread, so the request is not lost
            log.error("edit job failed: %s", safe_error(exc))
            changed, reply = {}, f"Could not update the report: {error_text(exc)}"
        with job._lock:
            if job.status == "running":
                save(job, {**record, **changed,
                           "chat": record["chat"] + [asked, {"role": "assistant", "text": reply}]})

    job = Job("edit", record["topic"], instruction, record)
    job.history = history
    return _start(job, work)
