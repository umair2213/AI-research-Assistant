"""
storage/history.py
──────────────────
Saved chats in SQLite (sessions/history.db). API keys are never stored here.

Every write touches one chat row inside a transaction, so two tabs cannot
overwrite each other's chats, and a deleted chat stays deleted. Updates carry
the revision the caller last saw, so a stale tab cannot silently replace a
newer report.

The old sessions/history.json is imported once and kept. A file that cannot be
read as what it should be is copied or moved aside, never overwritten.
"""

from __future__ import annotations

import html
import json
import re
import shutil
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator, Optional

from config.llm import as_text
from config.logging_setup import get_logger, safe_error

log = get_logger("history")

ROOT = Path(__file__).resolve().parent.parent
SESSIONS_DIR = ROOT / "sessions"
OUTPUT_DIR = ROOT / "output"

_JSON_FIELDS = ("log", "chat", "versions", "warnings", "files")
_FIELDS = ("topic", "report", "ts", "elapsed", *_JSON_FIELDS)


class StorageError(RuntimeError):
    """Saved chats could not be read or written. The message is safe to show."""


class ChatMissing(StorageError):
    pass


class ChatChanged(StorageError):
    pass


class ChatsDeleted(StorageError):
    """All chats were deleted while this one was being made."""


def new_record(topic: str, report: str, **extra) -> dict:
    record = {"id": None, "rev": 0, "topic": topic, "report": report,
              "ts": datetime.now().strftime("%b %d · %H:%M"), "elapsed": None,
              **{name: [] for name in _JSON_FIELDS}}
    record.update(extra)
    return record


def _legacy_log_line(line) -> Optional[dict]:
    """The JSON file stored log lines as HTML. Turn them back into (type, message)."""
    if not isinstance(line, str):
        return None
    css = re.match(r'<div class="ara-log-line ?([^"]*)">', line)
    etype = {"is-tool": "tool_call", "is-thought": "thought", "is-done": "node_done"}.get(
        css.group(1) if css else "", "info")
    text = re.sub(r"</?strong>", "**", line)
    text = re.sub(r"</?div[^>]*>", "", text)
    return {"type": etype, "message": html.unescape(text)}


def _legacy_record(item) -> Optional[dict]:
    if not isinstance(item, dict) or not item.get("topic"):
        return None
    report = as_text(item.get("report") or "")
    if not report.strip():
        return None

    def listed(name):
        value = item.get(name)
        return value if isinstance(value, list) else []

    elapsed = item.get("elapsed")
    return new_record(
        str(item["topic"]), report,
        ts=str(item.get("ts") or ""),
        elapsed=elapsed if isinstance(elapsed, (int, float)) else None,
        log=[entry for entry in map(_legacy_log_line, listed("log")) if entry],
        chat=[{"role": m["role"], "text": as_text(m.get("text") or "")} for m in listed("chat")
              if isinstance(m, dict) and m.get("role") in ("user", "assistant")],
        versions=[as_text(v) for v in listed("versions")],
    )


def _stamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S-%f")


class History:
    def __init__(self, directory: Path = SESSIONS_DIR, output_dir: Path = OUTPUT_DIR) -> None:
        self.db_path = Path(directory) / "history.db"
        self.json_path = Path(directory) / "history.json"
        self.output_dir = Path(output_dir)
        self.notices: list[str] = []    # recovery messages for the UI
        self._ready = False
        self._lock = threading.Lock()

    # ── connection ─────────────────────────────────────────────────────────

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        try:
            self._prepare()
            conn = sqlite3.connect(self.db_path, timeout=10, isolation_level=None)
            try:
                conn.row_factory = sqlite3.Row
                conn.execute("PRAGMA secure_delete = ON")   # deleted chats are zeroed on disk
                conn.execute("BEGIN IMMEDIATE")
                try:
                    yield conn
                    conn.execute("COMMIT")
                except BaseException:
                    if conn.in_transaction:
                        conn.execute("ROLLBACK")
                    raise
            finally:
                conn.close()
        except (sqlite3.Error, OSError) as exc:
            if isinstance(exc, sqlite3.DatabaseError) and not isinstance(exc, sqlite3.OperationalError):
                self._ready = False     # damaged file: check and set it aside on the next call
            log.error("history storage failed: %s", safe_error(exc))
            raise StorageError(f"Saved chats are unavailable ({type(exc).__name__}). "
                               "Check the sessions/ folder.") from exc

    def _prepare(self) -> None:
        with self._lock:
            if self._ready and self.db_path.exists():
                return
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                self._create()
            except sqlite3.OperationalError:
                raise                   # locked or read-only: the file itself is fine
            except sqlite3.DatabaseError:
                backup = self.db_path.with_name(f"{self.db_path.name}.corrupt-{_stamp()}")
                self.db_path.replace(backup)
                log.error("history database was damaged; moved aside")
                self.notices.append(f"The saved-chat database was damaged. It was kept as "
                                    f"sessions/{backup.name} and a new one was started.")
                self._create()
            self._ready = True

    def _create(self) -> None:
        conn = sqlite3.connect(self.db_path, timeout=10, isolation_level=None)
        try:
            if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise sqlite3.DatabaseError("integrity check failed")
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("CREATE TABLE IF NOT EXISTS chats (id TEXT PRIMARY KEY, rev INTEGER NOT NULL, "
                         "topic TEXT NOT NULL, report TEXT NOT NULL, ts TEXT, elapsed REAL, "
                         "log TEXT, chat TEXT, versions TEXT, warnings TEXT, files TEXT)")
            conn.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
            if not conn.execute("SELECT 1 FROM meta WHERE key = 'json_imported'").fetchone():
                if self._import_json(conn):
                    conn.execute("INSERT INTO meta VALUES ('json_imported', '1')")
            conn.execute("COMMIT")
        finally:
            conn.close()                # closing rolls back anything uncommitted

    def _import_json(self, conn) -> bool:
        """True when the import is settled; False to try again on the next start."""
        try:
            raw = self.json_path.read_bytes()
        except FileNotFoundError:
            return True
        except OSError as exc:
            log.error("old history file unreadable: %s", safe_error(exc))
            self.notices.append("The old chat file sessions/history.json could not be read.")
            return False
        try:
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, list):
                raise ValueError("not a list")
        except (ValueError, RecursionError):
            data, damaged = [], True
        else:
            damaged = False
        records = [r for r in map(_legacy_record, data) if r]
        for record in records:
            self._insert(conn, record)
        if damaged or len(records) != len(data):
            backup = self.json_path.with_name(f"{self.json_path.name}.corrupt-{_stamp()}")
            shutil.copy2(self.json_path, backup)
            log.warning("old history file partly unreadable; copy kept")
            self.notices.append(f"Some saved chats in the old file could not be read. "
                                f"A copy was kept as sessions/{backup.name}.")
        log.info("imported old history chats=%d", len(records))
        return True

    @staticmethod
    def _insert(conn, record: dict) -> None:
        record["id"], record["rev"] = uuid.uuid4().hex, 1
        values = [json.dumps(record[f], ensure_ascii=False) if f in _JSON_FIELDS else record[f]
                  for f in _FIELDS]
        conn.execute(f"INSERT INTO chats (id, rev, {', '.join(_FIELDS)}) "
                     f"VALUES ({', '.join('?' * (len(_FIELDS) + 2))})",
                     [record["id"], record["rev"], *values])

    # ── public ─────────────────────────────────────────────────────────────

    def list(self) -> list[dict]:
        """Newest first: id, topic and time only."""
        with self._transaction() as conn:
            rows = conn.execute("SELECT id, topic, ts FROM chats ORDER BY rowid DESC").fetchall()
        return [dict(row) for row in rows]

    def get(self, chat_id: str) -> Optional[dict]:
        with self._transaction() as conn:
            row = conn.execute("SELECT * FROM chats WHERE id = ?", (chat_id,)).fetchone()
        if row is None:
            return None
        record = dict(row)
        for name in _JSON_FIELDS:
            try:
                record[name] = json.loads(record[name] or "[]")
            except ValueError as exc:
                raise StorageError("This saved chat is damaged and cannot be opened.") from exc
        return record

    @staticmethod
    def _deletions(conn) -> int:
        row = conn.execute("SELECT value FROM meta WHERE key = 'deletions'").fetchone()
        return int(row[0]) if row else 0

    def generation(self) -> int:
        """How many times all chats have been deleted."""
        with self._transaction() as conn:
            return self._deletions(conn)

    def add(self, record: dict, generation: Optional[int] = None) -> dict:
        """Store a new chat. With a generation, refuse if "Delete all" ran since it was read."""
        record = dict(record)
        with self._transaction() as conn:
            if generation is not None and generation != self._deletions(conn):
                raise ChatsDeleted("All chats were deleted while this one was running.")
            self._insert(conn, record)
        return record

    def update(self, record: dict) -> dict:
        """Save a changed record. record["rev"] must be the revision it was read at."""
        values = [json.dumps(record[f], ensure_ascii=False) if f in _JSON_FIELDS else record[f]
                  for f in _FIELDS]
        with self._transaction() as conn:
            done = conn.execute(
                f"UPDATE chats SET rev = rev + 1, {', '.join(f + ' = ?' for f in _FIELDS)} "
                "WHERE id = ? AND rev = ?", [*values, record["id"], record["rev"]]).rowcount
            if not done:
                if conn.execute("SELECT 1 FROM chats WHERE id = ?", (record["id"],)).fetchone():
                    raise ChatChanged("This chat was changed in another tab, so nothing was saved.")
                raise ChatMissing("This chat was deleted in another tab, so nothing was saved.")
        return {**record, "rev": record["rev"] + 1}

    def delete_all(self) -> int:
        """Delete every chat, its recorded report files and the old-format copies.

        Returns how many files could not be removed.
        """
        with self._transaction() as conn:
            rows = conn.execute("SELECT files FROM chats").fetchall()
            conn.execute("DELETE FROM chats")
            conn.execute("INSERT OR REPLACE INTO meta VALUES ('deletions', ?)",
                         (str(self._deletions(conn) + 1),))

        paths: list[Path] = []
        output = self.output_dir.resolve()
        for row in rows:
            try:
                names = json.loads(row["files"] or "[]")
            except ValueError:
                continue
            for name in names:
                path = Path(name)
                if path.resolve().parent == output:     # never delete outside output/
                    paths.append(path)
        folder = self.db_path.parent
        paths += [self.json_path, self.json_path.with_suffix(".tmp"),
                  *folder.glob(f"{self.json_path.name}.corrupt-*"),
                  *folder.glob(f"{self.db_path.name}.corrupt-*")]
        failed = 0
        for path in paths:
            try:
                path.unlink(missing_ok=True)
            except OSError as exc:
                failed += 1
                log.error("could not delete a saved file: %s", safe_error(exc))
        log.info("deleted all chats=%d failed_files=%d", len(rows), failed)
        return failed


_default: Optional[History] = None
_default_lock = threading.Lock()


def get_history() -> History:
    """One store per process (Streamlit re-runs main.py, but not this module)."""
    global _default
    with _default_lock:
        if _default is None:
            _default = History()
        return _default
