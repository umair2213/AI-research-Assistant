"""
config/errors.py
─────────────────
Errors a research or edit run can end with. `str(exc)` is always a short plain
message that is safe to show in the UI or CLI: no keys, paths or provider payloads.
"""


class RunError(RuntimeError):
    """A run failed for an expected reason."""


class QuotaError(RunError):
    """Rate limit or quota still exceeded after the retries."""


class AuthError(RunError):
    """The provider rejected the API key."""


class RunTimeout(RunError):
    """A call or the whole run ran out of time."""


class RunCancelled(RunError):
    """The user cancelled the run."""
