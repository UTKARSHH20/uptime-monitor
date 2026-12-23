"""The alert state machine: the whole interview, as one pure function.

THIS FILE IS A STUB ON PURPOSE.

You write it yourself on night 5, and you have to be able to explain it, so
there is no implementation here to copy.

The contract (build spec, "Part two: the alert state machine"):
  - It takes the site's current state and one check result, and returns the new
    state plus whether anything should be sent. No database, no network, no
    clock inside it. That is what makes it ten lines of tests.
  - First failure in a row: count it, send nothing.
  - Second failure in a row while the site is up: mark it down, send one "down"
    email.
  - Third failure, fourth, hundredth: silence. It is already down and you
    already know.
  - First success while the site is down: mark it up, send one "up" (recovery)
    email.
  - A success at any point resets the failure count to zero, so a fail then a
    pass never sends anything. That is what kills the noise from one dropped
    packet.

TODO(night 5): implement decide(), then the table-driven test that covers every
    transition in the list above. That test is the one that matters.
TODO(night 6): the sender, the alert row, and the retry with backoff when a send
    fails. The state change is committed before the email is attempted.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SiteState:
    """What we know about a site before a check: the two fields in site_state."""

    status: str  # "up" or "down"
    consecutive_failures: int


@dataclass(frozen=True)
class Decision:
    """What the state machine decided: the state after the check, and the alert."""

    state: SiteState
    alert: str | None  # None, "down" or "up"


def decide(state: SiteState, *, ok: bool) -> Decision:
    """Given the state before a check and whether it passed, return the state
    after it and the alert to send, if any.
    """
    if ok:
        if state.status == "down":
            return Decision(state=SiteState(status="up", consecutive_failures=0), alert="up")
        return Decision(state=SiteState(status="up", consecutive_failures=0), alert=None)

    failures = state.consecutive_failures + 1
    if state.status == "down":
        return Decision(state=SiteState(status="down", consecutive_failures=failures), alert=None)

    if failures >= 2:
        return Decision(state=SiteState(status="down", consecutive_failures=failures), alert="down")

    return Decision(state=SiteState(status="up", consecutive_failures=failures), alert=None)
