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
  state is kept, as for any server that can't be read);
- gives a silent server SILENT_SERVER_SECONDS instead of three tries of
  REQUEST_TIMEOUT_SECONDS. After UNANSWERED_LIMIT requests in a row without
  an answer, that client's remaining requests fail at once too. One slow
  request alone doesn't write off a server that answers the others.
"""

from contextvars import ContextVar
from dataclasses import dataclass, field

# Requests in a row without an answer before a server counts as silent.
UNANSWERED_LIMIT = 2


@dataclass(slots=True)
class ManualCheck:
    """Progress, rate limits and silent servers of one manual check."""

    done: int = 0
    total: int = 0
    # id() of each API client that was rate limited during this check.
    rate_limited: set[int] = field(default_factory=set)
    # id() of an API client -> its requests in a row that got no answer.
    unanswered: dict[int, int] = field(default_factory=dict)

    def is_silent(self, client: object) -> bool:
        """Whether the client's server stopped answering during this check."""
        return self.unanswered.get(id(client), 0) >= UNANSWERED_LIMIT

    def got_answer(self, client: object) -> None:
        """Note that the client's server answered."""
        self.unanswered.pop(id(client), None)

    def got_no_answer(self, client: object) -> None:
        """Note that a request of the client timed out."""
        self.unanswered[id(client)] = self.unanswered.get(id(client), 0) + 1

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
