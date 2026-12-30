"""
config/runtime.py
──────────────────
Everything that belongs to ONE run: its time budget, cancel flag, progress
callback and warnings. It is held in a ContextVar, so concurrent sessions never
see each other's state.

It also provides the two guards every slow call goes through:
  call_with_timeout  – returns control when the timer expires or the user cancels
  invoke_with_retry  – one retry layer: 1 attempt + 3 retries, transient errors only
"""

from __future__ import annotations

import contextvars
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Callable, Iterator, Optional

from config.errors import AuthError, QuotaError, RunCancelled, RunError, RunTimeout
from config.llm import clean_text
from config.logging_setup import get_logger, safe_error

log = get_logger("runtime")

MAX_RETRIES = 3
MAX_RETRY_AFTER = 30.0
_BACKOFF = (2.0, 4.0, 8.0)


class Run:
    """State of one research or edit run."""

    def __init__(self, timeout: Optional[float] = None,
                 callback: Optional[Callable[[dict], None]] = None,
                 cancel_event: Optional[threading.Event] = None) -> None:
        self.deadline = time.monotonic() + timeout if timeout else None
        self.callback = callback
        self.cancel_event = cancel_event
        self.warnings: list[str] = []
        self.closed = False

    def emit(self, event: dict) -> None:
        if self.callback is None or self.closed:
            return
        # Events are saved with the chat, so their text must be encodable.
        event = {k: clean_text(v) if isinstance(v, str) else v for k, v in event.items()}
        try:
            self.callback(event)
        except Exception as exc:  # a UI error must never crash the run
            log.warning("status callback failed: %s", safe_error(exc))

    def warn(self, message: str, node: str = "") -> None:
        if message not in self.warnings:
            self.warnings.append(message)
            self.emit({"type": "warning", "node": node, "message": message})


_run: ContextVar[Optional[Run]] = ContextVar("run", default=None)
# Deadline of the enclosing phase or call, and "the caller gave up on us" flags.
_deadline: ContextVar[Optional[float]] = ContextVar("deadline", default=None)
_abandoned: ContextVar[tuple] = ContextVar("abandoned", default=())


@contextmanager
def use_run(run: Run) -> Iterator[Run]:
    token = _run.set(run)
    try:
        yield run
    finally:
        run.closed = True  # late events from abandoned threads are dropped
        _run.reset(token)


def current_run() -> Run:
    """The run in progress, or an unlimited one when called outside a run."""
    return _run.get() or Run()


def remaining() -> Optional[float]:
    """Seconds left before the nearest deadline; None when there is no limit."""
    limits = [d for d in (current_run().deadline, _deadline.get()) if d is not None]
    return min(limits) - time.monotonic() if limits else None


def check() -> None:
    """Raise if the run was cancelled or is out of time. Call between steps."""
    run = current_run()
    if any(flag.is_set() for flag in _abandoned.get()):
        raise RunTimeout("The step was abandoned because it took too long.")
    if run.cancel_event is not None and run.cancel_event.is_set():
        raise RunCancelled("The run was cancelled.")
    left = remaining()
    if left is not None and left <= 0:
        raise RunTimeout("The run reached its time limit.")


@contextmanager
def time_limit(seconds: float) -> Iterator[None]:
    """Tighten the deadline for a phase of the run."""
    new = time.monotonic() + seconds
    old = _deadline.get()
    token = _deadline.set(new if old is None else min(old, new))
    try:
        yield
    finally:
        _deadline.reset(token)


def _pause(seconds: float) -> None:
    """Sleep that ends early on cancel."""
    cancel = current_run().cancel_event
    if cancel is not None:
        cancel.wait(seconds)
    else:
        time.sleep(seconds)
    check()


def call_with_timeout(fn: Callable[[], Any], timeout: float) -> Any:
    """
    Run fn in a daemon thread and wait at most `timeout` seconds (less if the run
    budget is smaller). A thread cannot be killed: an expired call is abandoned,
    and its own network timeout ends it later.
    """
    check()
    left = remaining()
    limit = timeout if left is None else min(timeout, left)
    give_up = threading.Event()
    done = threading.Event()
    box: dict[str, Any] = {}

    def target() -> None:
        _abandoned.set(_abandoned.get() + (give_up,))
        try:
            with time_limit(limit):
                box["value"] = fn()
        except BaseException as exc:  # handed to the caller below
            box["error"] = exc
        finally:
            done.set()

    ends = time.monotonic() + limit
    context = contextvars.copy_context()
    threading.Thread(target=context.run, args=(target,), daemon=True).start()
    cancel = current_run().cancel_event
    while not done.wait(0.05):
        if cancel is not None and cancel.is_set():
            give_up.set()
            raise RunCancelled("The run was cancelled.")
        if time.monotonic() >= ends:
            give_up.set()
            raise RunTimeout("A call did not finish in time.")
    if "error" in box:
        raise box["error"]
    return box.get("value")


# ── Retry policy ──────────────────────────────────────────────────────────────

def _status_of(exc: BaseException) -> Optional[int]:
    status = getattr(exc, "status_code", None)
    if status is None:
        status = getattr(getattr(exc, "response", None), "status_code", None)
    if status is None and exc.args and isinstance(exc.args[0], dict):
        status = exc.args[0].get("code")  # OpenRouter: HTTP 200 with an error body
    try:
        return int(status)
    except (TypeError, ValueError):
        return None


def _classify(exc: BaseException) -> tuple[str, int]:
    """(kind, maximum retries) for a provider error."""
    status = _status_of(exc)
    name = type(exc).__name__
    if status in (402, 429) or "RateLimit" in name:
        return "quota", MAX_RETRIES
    if status in (401, 403):
        return "auth", 0
    if isinstance(exc, (RunTimeout, TimeoutError)) or "Timeout" in name or status == 408:
        return "timeout", MAX_RETRIES
    if (status is not None and (status >= 500 or status == 409)) or "Connection" in name \
            or isinstance(exc, ConnectionError):
        return "unavailable", MAX_RETRIES
    if status is not None:
        return "rejected", 0
    if name in {"JSONDecodeError", "APIResponseValidationError", "ValidationError", "IndexError", "KeyError"} \
            or "choices" in str(exc):
        return "unavailable", 1  # unreadable answer: worth one more try
    return "unknown", 0


def _final_error(kind: str, status: Optional[int], attempts: int) -> RunError:
    tried = f"tried {attempts} time{'s' if attempts != 1 else ''}"
    if kind == "quota":
        return QuotaError(
            f"Rate limit or quota exceeded at the model provider ({tried}). "
            "Wait a while, check your plan or credits, or choose another model."
        )
    if kind == "auth":
        return AuthError("The model provider rejected the API key. Check the key and try again.")
    if kind == "timeout":
        return RunTimeout(f"The model provider did not respond in time ({tried}). Try again later.")
    if kind == "unavailable":
        return RunError(f"The model provider is unavailable ({tried}). Try again later.")
    if status == 404:
        return RunError("The model was not found or is not available for this key. Check the model name.")
    if status is not None:
        return RunError(
            f"The model provider rejected the request (HTTP {status}). "
            "Check that the model exists and supports tool calling."
        )
    return RunError("The model call failed unexpectedly. See the log for details.")


def _retry_after(exc: BaseException) -> Optional[float]:
    headers = getattr(getattr(exc, "response", None), "headers", None)
    try:
        return min(max(float(headers.get("retry-after")), 0.0), MAX_RETRY_AFTER)
    except (AttributeError, TypeError, ValueError):
        return None


def invoke_with_retry(fn: Callable[[], Any], timeout: float) -> Any:
    """Call a provider: 1 attempt + at most 3 retries, each with its own timer."""
    attempt = 0
    while True:
        attempt += 1
        check()
        started = time.monotonic()
        try:
            return call_with_timeout(fn, timeout)
        except RunCancelled:
            raise
        except Exception as exc:
            if isinstance(exc, RunError) and not isinstance(exc, RunTimeout):
                raise
            kind, retries = _classify(exc)
            status = _status_of(exc)
            left = remaining()
            # The budget ran out while the provider was still silent after a full wait or a
            # retry: that is the provider not answering, and the message has to say so.
            if (kind == "timeout" and left is not None and left <= 0
                    and (attempt > 1 or time.monotonic() - started >= timeout)):
                raise _final_error(kind, status, attempt) from exc
            check()  # cancelled, or out of budget for another reason
            delay = _retry_after(exc)
            if delay is None:
                delay = _BACKOFF[min(attempt - 1, len(_BACKOFF) - 1)]
            if attempt > retries or (left is not None and left <= delay):
                log.error("provider call failed kind=%s status=%s attempts=%d error=%s",
                          kind, status or "-", attempt, safe_error(exc))
                raise _final_error(kind, status, attempt) from exc
            log.warning("provider call failed kind=%s status=%s, retry %d/%d in %.1fs",
                        kind, status or "-", attempt, retries, delay)
            reason = {"quota": "rate limit or quota", "timeout": "no response in time"}.get(
                kind, "provider error")
            current_run().emit({"type": "retry", "node": "",
                                "message": f"Model call failed ({reason}). Retry {attempt} of {retries}."})
            _pause(delay)
