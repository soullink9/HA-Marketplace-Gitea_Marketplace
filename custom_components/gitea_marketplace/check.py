"""The check for updates the panel's "Check for updates" starts.

Everything such a check reads runs inside one asyncio context, and
CURRENT_CHECK holds its ManualCheck there. The coordinators, the blueprint
coordinator and the API clients look it up instead of being handed it, so
the scheduled checks (which run outside that context) behave as before.

A manual check
- counts its work (repositories and blueprint files), for the panel's
  "Checking for updates… 12 of 40"; the total grows while the servers are
  listed, so it is an estimate until the end;
- does not wait out a rate limit: the first one marks that server's client,
  and its remaining requests in this check fail at once (the last known
  state is kept, as for any server that can't be read).
"""

from contextvars import ContextVar
from dataclasses import dataclass, field


@dataclass(slots=True)
class ManualCheck:
    """Progress and rate limits of one manual check."""

    done: int = 0
    total: int = 0
    # id() of each API client that was rate limited during this check.
    rate_limited: set[int] = field(default_factory=set)

    def as_dict(self) -> dict[str, int]:
        """The progress, for the panel."""
        return {"done": self.done, "total": self.total}


CURRENT_CHECK: ContextVar[ManualCheck | None] = ContextVar("gitea_marketplace_manual_check", default=None)


def add_work(count: int) -> None:
    """Count more items the running manual check will read (no-op otherwise)."""
    if (check := CURRENT_CHECK.get()) is not None:
        check.total += count


def work_done() -> None:
    """Count one item of the running manual check as read (no-op otherwise)."""
    if (check := CURRENT_CHECK.get()) is not None:
        check.done += 1
