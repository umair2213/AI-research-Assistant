"""
app/auth.py
───────────
Optional shared password for the web UI (APP_PASSWORD).

This is one password, not user accounts: everyone who has it sees all chats.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import threading
import time
from typing import Optional

from config.logging_setup import get_logger, register_secret

log = get_logger("auth")

WRONG_PASSWORD_DELAY = 2.0
# Clients with an attempt in progress. A wrong one stays in here for the delay, and
# further attempts from that client are turned away unchecked, so each address gets
# one guess per delay and nothing ever queues behind someone else.
_busy: set[str] = set()
_busy_lock = threading.Lock()


def password() -> str:
    return os.getenv("APP_PASSWORD", "").strip()


def check(entered: str, client: str = "") -> Optional[bool]:
    """True or False for the password; None if it was not checked (try again shortly).

    client identifies who is asking (the IP address; "" for this computer).
    """
    expected = password()
    register_secret(expected)
    with _busy_lock:
        if client in _busy:
            return None
        _busy.add(client)
    try:
        ok = hmac.compare_digest(hashlib.sha256(entered.encode("utf-8")).digest(),
                                 hashlib.sha256(expected.encode("utf-8")).digest())
        if not ok:
            log.warning("wrong password entered")
            time.sleep(WRONG_PASSWORD_DELAY)
        return ok
    finally:
        with _busy_lock:
            _busy.discard(client)
