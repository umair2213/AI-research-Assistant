"""
agents/tool_loop.py
────────────────────
Runs the tool calls of one agent safely: every call gets an answer, errors go back
to the model, each tool has a call limit, a repeated successful call returns the
earlier result without running again, a failing tool is switched off, and each call
has a timer.
"""

from __future__ import annotations

import contextvars
import json
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

from langchain_core.messages import AIMessage, ToolMessage

from agents.sources import Source, extract_sources, is_failure, result_text, untrusted
from config import settings
from config.errors import AuthError, QuotaError, RunCancelled, RunTimeout
from config.llm import as_text, clean_text
from config.logging_setup import get_logger, safe_error
from config.runtime import call_with_timeout, check, current_run

log = get_logger("tools_loop")

MAX_CALLS_PER_TURN = 8
MAX_FAILURES_PER_TOOL = 3
MAX_CALLS_PER_TOOL = 5       # in one agent run; after that the tool is switched off
MAX_CONSECUTIVE_CALLS = 3    # of one tool, until another tool is used
MAX_RUNS_PER_CALL = 2        # an identical call that failed may be tried once more
MAX_STALLED_ROUNDS = 3       # the first bad round plus two more tries
MAX_RESULT_CHARS = 6000      # per tool result sent to the model
MAX_HISTORY_CHARS = 40000    # all tool results together
_SHORTENED_CHARS = 500
_MAX_ARG_CHARS = 500         # per argument kept in the history
_MAX_ARGS_CHARS = 2000       # all arguments of one call kept in the history


def _clean(value):
    """Tool arguments without lone surrogates, which cannot be sent back to the model."""
    if isinstance(value, str):
        return clean_text(value)
    if isinstance(value, dict):
        return {_clean(k): _clean(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_clean(v) for v in value]
    return value


def _for_history(args: dict) -> dict:
    short = {k: v[:_MAX_ARG_CHARS] + "…" if isinstance(v, str) and len(v) > _MAX_ARG_CHARS else v
             for k, v in args.items()}
    if len(json.dumps(short, default=str)) > _MAX_ARGS_CHARS:
        return {"note": "long arguments omitted"}
    return short


def _key(call: dict) -> str:
    return call["name"] + json.dumps(call["args"], sort_keys=True, default=str)


def _repeated(answer: str) -> str:
    return f"This exact call was already made, so it was not run again. Its result:\n{answer}"


class ToolBox:
    def __init__(self, node: str, tools: list, verb: str = "Calling") -> None:
        self.node = node
        self.verb = verb
        self.tools = {t.name: t for t in tools}
        self.sources: list[Source] = []
        self.results: list[str] = []       # successful raw results, in order
        self.failed_tools: set[str] = set()
        self._failures: dict[str, int] = {}
        self._calls: dict[str, int] = {}     # accepted calls per tool
        self._last_tool = ""
        self._streak = 0
        self._runs: dict[str, int] = {}      # executions per identical call
        self._answers: dict[str, str] = {}   # successful answers per identical call
        self._stalled = 0

    @property
    def stuck(self) -> bool:
        """The agent keeps asking for things that cannot make progress."""
        all_disabled = self.tools and all(
            self._failures.get(n, 0) >= MAX_FAILURES_PER_TOOL
            or self._calls.get(n, 0) >= MAX_CALLS_PER_TOOL for n in self.tools)
        return bool(all_disabled) or self._stalled >= MAX_STALLED_ROUNDS

    def run(self, response: AIMessage) -> list:
        """The AI message (made well formed) followed by one ToolMessage per call."""
        valid = [dict(c) for c in (response.tool_calls or [])]
        invalid = [dict(c) for c in (getattr(response, "invalid_tool_calls", None) or [])]
        # Calls beyond the limit are dropped from the history altogether.
        dropped = len(valid) + len(invalid) - MAX_CALLS_PER_TURN
        valid = valid[:MAX_CALLS_PER_TURN]
        invalid = invalid[:MAX_CALLS_PER_TURN - len(valid)]
        rebuild = dropped > 0 or bool(invalid)
        ids: set[str] = set()
        for call in valid + invalid:
            given = call.get("id")
            call["id"] = clean_text(given or "")
            if not call["id"] or call["id"] in ids:  # every call needs its own answer
                call["id"] = f"call_{uuid.uuid4().hex[:12]}"
            rebuild = rebuild or call["id"] != given
            ids.add(call["id"])
            name = call.get("name")
            call["name"] = clean_text(name or "")[:100] or "unknown"
            rebuild = rebuild or call["name"] != name
        for call in valid:
            args = _clean(call["args"])
            rebuild = rebuild or args != call["args"] or _for_history(args) != args
            call["args"] = args
        content = as_text(response.content)
        if rebuild or clean_text(content) != content:
            # Providers reject history with broken arguments or unanswered ids.
            response = AIMessage(
                content=clean_text(content),
                tool_calls=[{"name": c["name"], "args": _for_history(c["args"]), "id": c["id"]}
                            for c in valid]
                + [{"name": c["name"], "args": {}, "id": c["id"]} for c in invalid],
            )

        answers: dict[str, str] = {}
        to_run = []
        pending: set[str] = set()            # identical calls about to run in this turn
        repeats = []                         # (call, key) waiting for one of those
        for call in valid:
            refusal = self._refusal(call, pending)
            if refusal:
                answers[call["id"]] = refusal
                continue
            key = _key(call)
            if key in self._answers:
                answers[call["id"]] = _repeated(self._answers[key])
            elif key in pending:
                repeats.append((call, key))
            else:
                self._runs[key] = self._runs.get(key, 0) + 1
                pending.add(key)
                to_run.append(call)
        for call in invalid:
            answers[call["id"]] = ("[Tool ERROR] The arguments were not a valid JSON object. "
                                   "Call the tool again with one.")
        self._stalled = 0 if to_run else self._stalled + 1

        if to_run:
            with ThreadPoolExecutor(max_workers=4) as pool:
                futures = [pool.submit(contextvars.copy_context().run, self._call, c) for c in to_run]
                for call, future in zip(to_run, futures):
                    answers[call["id"]] = self._record(call, future.result())
        for call, key in repeats:
            answers[call["id"]] = (_repeated(self._answers[key]) if key in self._answers
                                   else "[Tool ERROR] The same call in this turn did not succeed.")
        check()
        if dropped > 0:
            last = (valid + invalid)[-1]["id"]
            answers[last] += (f"\n{dropped} further calls were not run: at most "
                              f"{MAX_CALLS_PER_TURN} calls per turn.")

        messages = [response]
        for call in valid + invalid:
            messages.append(ToolMessage(content=answers[call["id"]], tool_call_id=call["id"],
                                        name=call["name"]))
        return messages

    def _refusal(self, call: dict, pending: set[str]) -> str:
        name = call["name"]
        if name not in self.tools:
            return f"[Tool ERROR] There is no tool called that. Available: {', '.join(self.tools) or 'none'}."
        if self._failures.get(name, 0) >= MAX_FAILURES_PER_TOOL:
            return "[Tool ERROR] This tool is switched off after repeated failures. Do not call it again."
        if self._calls.get(name, 0) >= MAX_CALLS_PER_TOOL:
            return (f"[Tool ERROR] This tool has been used {MAX_CALLS_PER_TOOL} times and is now "
                    "switched off. Do not call it again.")
        if name == self._last_tool and self._streak >= MAX_CONSECUTIVE_CALLS:
            return (f"[Tool ERROR] Not run: this tool was called {MAX_CONSECUTIVE_CALLS} times in "
                    "a row. Use another tool first, or continue with the results you have.")
        key = _key(call)
        if (self._runs.get(key, 0) >= MAX_RUNS_PER_CALL
                and key not in self._answers and key not in pending):
            return ("[Tool ERROR] Not run again: this exact call has already failed twice. "
                    "Try something else.")
        # Only accepted calls count; refused ones neither use up the limit nor end a streak.
        self._calls[name] = self._calls.get(name, 0) + 1
        self._streak = self._streak + 1 if name == self._last_tool else 1
        self._last_tool = name
        return ""

    def _call(self, call: dict) -> tuple[bool, object]:
        """Runs in a pool thread. Returns (succeeded, result or error text)."""
        name, args = call["name"], call["args"]
        preview = ", ".join(f"{k}={repr(v)[:60]}" for k, v in args.items())
        current_run().emit({"type": "tool_call", "node": self.node, "tool": name,
                            "message": f"{self.verb} **{name}**({preview})"})
        timeout = settings.LLM_TIMEOUT if "summar" in name else min(settings.LLM_TIMEOUT,
                                                                    3 * settings.WEB_TIMEOUT)
        started = time.perf_counter()
        try:
            result = call_with_timeout(lambda: self.tools[name].invoke(args), timeout)
        except (QuotaError, AuthError, RunCancelled):
            raise  # these end the run
        except RunTimeout:
            log.warning("tool=%s timed out after %.2fs", name, time.perf_counter() - started)
            return False, "[Tool ERROR] The tool did not answer in time."
        except Exception as exc:
            log.warning("tool=%s failed after %.2fs: %s", name, time.perf_counter() - started,
                        safe_error(exc))
            return False, f"[Tool ERROR] The tool failed ({type(exc).__name__}). Try something else."
        ok = not is_failure(result)
        log.info("tool=%s ok=%s output_chars=%d in %.2fs",
                 name, ok, len(result_text(result)), time.perf_counter() - started)
        return ok, result

    def _record(self, call: dict, outcome: tuple[bool, object]) -> str:
        ok, result = outcome
        name = call["name"]
        text = clean_text(result_text(result)[:MAX_RESULT_CHARS])
        if not ok:
            self._failures[name] = self._failures.get(name, 0) + 1
            self.failed_tools.add(name)
            # Error text can quote a remote server, so it is untrusted too.
            return f"[Tool ERROR] The call did not succeed.\n{untrusted(text)}"
        # A remote API's JSON can hold lone surrogates, also as escapes, so the sources
        # are cleaned after parsing.
        self.results.append(clean_text(result_text(result)))
        self.sources.extend(Source(clean_text(s.url), clean_text(s.title), clean_text(s.text))
                            for s in extract_sources(name, call["args"], result))
        answer = self._answers[_key(call)] = untrusted(text)
        return answer


def trim_history(messages: list, limit: int = MAX_HISTORY_CHARS) -> list:
    """Shorten the oldest tool results once together they exceed the limit."""
    total = 0
    trimmed = []
    for message in reversed(messages):
        if isinstance(message, ToolMessage):
            total += len(message.content)
            if total > limit and len(message.content) > _SHORTENED_CHARS:
                message = message.model_copy(update={
                    "content": message.content[:_SHORTENED_CHARS] + "\n… (older result shortened)"})
        trimmed.append(message)
    return trimmed[::-1]


def known_names(calls: list, tools: list) -> str:
    """Tool names for the log; names invented by the model are never written."""
    known = {t.name for t in tools}
    names = [c.get("name") if c.get("name") in known else "unknown" for c in calls]
    return ",".join(names) or "-"


